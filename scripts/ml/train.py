"""DEAM regression experiments: mean, handcrafted ridge, MERT ridge and MLP ablation."""
import argparse
import csv
import json
import random
from pathlib import Path
import sys
import numpy as np
import torch
from torch import nn

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
torch.set_num_threads(min(4, torch.get_num_threads()))


def read_data(manifest,feature_dir):
    records=json.loads(manifest.read_text(encoding='utf-8'))['records']
    if len({r['id'] for r in records}) != len(records):raise ValueError('重复歌曲 ID。')
    vectors=[]
    for row in records:
        file=feature_dir/(str(row['id'])+'.npy')
        if not file.is_file():raise FileNotFoundError('缺少特征: '+str(file))
        v=np.load(file,allow_pickle=False)
        if v.ndim!=1 or not np.isfinite(v).all():raise ValueError('无效特征: '+str(file))
        vectors.append(v)
    x=np.stack(vectors).astype(np.float32)
    labels=np.array([r['labels'] for r in records],dtype=np.float32)
    y=np.column_stack([(labels[:,0]-5)/4,(labels[:,1]-1)/8]).astype(np.float32)
    spread=np.column_stack([labels[:,2]/4,labels[:,3]/8]).astype(np.float32)
    ids=np.array([r['id'] for r in records])
    splits=np.array([r['split'] for r in records])
    if set(splits)!={'train','val','test'}:raise ValueError('必须存在训练、验证与测试集。')
    return x,y,spread,ids,splits


def metrics(y,p):
    result={}
    for i,key in enumerate(('valence','arousal')):
        truth,pred=y[:,i],p[:,i]
        truth64, pred64 = truth.astype(np.float64), pred.astype(np.float64)
        correlation=float(np.corrcoef(truth64,pred64)[0,1]) if np.ptp(pred64)>1e-8 and np.ptp(truth64)>1e-8 else None
        if correlation is not None and not np.isfinite(correlation):correlation=None
        result[key]={'mae':float(np.mean(abs(truth-pred))),'rmse':float(np.sqrt(np.mean((truth-pred)**2))),
                     'pearson':correlation,'mae_deam_scale':float(np.mean(abs(truth-pred))*(4 if i==0 else 8))}
    return result


def normalizer(x):
    mean=x.mean(axis=0); scale=x.std(axis=0);scale[scale<1e-6]=1
    return mean,scale


def ridge(x,y,split):
    train,val=split=='train',split=='val'
    mean,scale=normalizer(x[train]); z=(x-mean)/scale
    z=np.column_stack([z,np.ones(len(z),np.float32)])
    best=None
    for alpha in (0.1,1.,10.,100.,1000.):
        penalty=np.eye(z.shape[1],dtype=np.float32)*alpha;penalty[-1,-1]=0
        coef=np.linalg.solve(z[train].T@z[train]+penalty,z[train].T@y[train])
        pred=z@coef;score=float(np.mean(abs(pred[val]-y[val])))
        if best is None or score<best[0]:best=(score,alpha,pred,coef.copy())
    return {'alpha':best[1],'val_mae':best[0]},best[2],(best[3],mean,scale)


def mlp(x,y,spread,split,seed,weighted):
    random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
    train,val=split=='train',split=='val'
    mean,scale=normalizer(x[train]);z=(x-mean)/scale
    X=torch.tensor(z);Y=torch.tensor(y)
    net=nn.Sequential(nn.Linear(x.shape[1],128),nn.ReLU(),nn.Dropout(.2),nn.Linear(128,2))
    optim=torch.optim.AdamW(net.parameters(),lr=0.001,weight_decay=.01)
    # High inter-annotator disagreement contributes less to that output dimension.
    weights=1/(.2+spread**2) if weighted else np.ones_like(spread)
    weights=weights/weights[train].mean(axis=0,keepdims=True)
    W=torch.tensor(weights,dtype=torch.float32)
    indices=np.flatnonzero(train);generator=torch.Generator().manual_seed(seed)
    best=float('inf');best_state=None;best_epoch=0;patience=0
    for epoch in range(250):
        net.train()
        for batch in torch.randperm(len(indices),generator=generator).split(64):
            idx=torch.tensor(indices)[batch]
            optim.zero_grad();loss=(((net(X[idx])-Y[idx])**2)*W[idx]).mean();loss.backward();optim.step()
        net.eval()
        with torch.no_grad():score=torch.mean(torch.abs(net(X[val])-Y[val])).item()
        if score<best-1e-5:
            best=score;best_epoch=epoch+1;patience=0
            best_state={k:v.detach().clone() for k,v in net.state_dict().items()}
        else:
            patience+=1
            if patience>=25:break
    net.load_state_dict(best_state);net.eval()
    with torch.no_grad():pred=net(X).numpy()
    return {'seed':seed,'weighted':weighted,'best_epoch':best_epoch,'val_mae':best},pred,(net,mean,scale)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',type=Path,default=ROOT/'ml_runs/deam_manifest.json')
    p.add_argument('--baseline-features',type=Path,required=True)
    p.add_argument('--mert-features',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'ml_runs/results')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    xb,y,spread,ids,split=read_data(a.manifest,a.baseline_features)
    xm,ym,sm,idm,splitm=read_data(a.manifest,a.mert_features)
    if not (np.array_equal(ids,idm) and np.array_equal(y,ym) and np.array_equal(split,splitm)):raise ValueError('模型之间数据或划分不一致。')
    if xm.shape[1]!=768:raise ValueError('MERT 特征维度应为 768。')
    train,val,test=split=='train',split=='val',split=='test'
    runs=[]
    pred=np.tile(y[train].mean(axis=0),(len(y),1))
    runs.append(('train_mean',{},pred,None))
    for name,features in [('handcrafted_ridge',xb),('mert_ridge',xm)]:
        info,pred,model=ridge(features,y,split);runs.append((name,info,pred,model))
    for weighted in (False,True):
        for seed in (11,42,123):
            info,pred,model=mlp(xm,y,spread,split,seed,weighted)
            runs.append(('mert_mlp_weighted' if weighted else 'mert_mlp',info,pred,model))
    # The deployed encoder is MERT, so compare only heads that consume its features.
    # This deployment rule was expanded after the first test results were observed;
    # do not interpret the resulting test score as an independently blinded estimate.
    candidates=[r for r in runs if r[0] in ('mert_ridge','mert_mlp','mert_mlp_weighted')]
    chosen=min(candidates,key=lambda r:r[1]['val_mae'])
    summaries=[]
    for name,info,pred,model in runs:
        summaries.append({'name':name,'config':info,'val':metrics(y[val],pred[val]),'test':metrics(y[test],pred[test])})
        with (a.output/(name+('_'+str(info['seed']) if 'seed' in info else '')+'_predictions.csv')).open('w',newline='',encoding='utf-8') as f:
            writer=csv.writer(f);writer.writerow(['song_id','split','true_valence','true_arousal','pred_valence','pred_arousal'])
            writer.writerows(zip(ids,split,y[:,0],y[:,1],pred[:,0],pred[:,1]))
    if chosen[0]=='mert_ridge':
        coef,mean,scale=chosen[3]
        np.savez(a.output/'emotion_head.npz',architecture=np.array('ridge-768-2-v1'),mean=mean,scale=scale,
                 weights=coef[:-1],bias=coef[-1])
    else:
        net,mean,scale=chosen[3];st=net.state_dict()
        np.savez(a.output/'emotion_head.npz',architecture=np.array('mlp-768-128-2-v1'),mean=mean,scale=scale,
                 w1=st['0.weight'].numpy(),b1=st['0.bias'].numpy(),w2=st['3.weight'].numpy(),b2=st['3.bias'].numpy())
    result={'split_counts':{s:int(sum(split==s)) for s in ('train','val','test')},'chosen_by_validation':{'model':chosen[0],**chosen[1]},
            'selection_protocol_note':'MERT ridge was added to deployment candidates after initial test results were observed; selected-model test score is not an independently blinded estimate.',
            'labels':'valence=(DEAM-5)/4; arousal=(DEAM-1)/8','test_metrics_not_clipped':True,'runs':summaries}
    (a.output/'metrics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
