"""Generate original, deterministic demo loops using only Python's standard library.

These are synthetic placeholder soundtracks, not a training dataset or LoL assets.
Run again to reproduce all bundled WAV files and their hand-labelled catalog.
"""
from array import array
from pathlib import Path
import json
import math
import random
import sys
import wave

ROOT = Path(__file__).resolve().parent.parent
RATE = 22050
SPECS = [
    ("quiet", "启程之前", "把喧嚣留在峡谷之外。", "CLIENT / AMBIENT", .10, .18, 80, [45, 41, 48, 43], [0, 3, 7], ["client", "game"], ["氛围", "低能量"]),
    ("draft", "落子无声", "每一次选择，都是故事的伏笔。", "DRAFT / STRATEGY", .15, .58, 112, [50, 46, 53, 48], [0, 3, 7], ["bp", "game"], ["BP", "蓄势"]),
    ("draft2", "星盘之上", "在倒计时里，找到自己的节奏。", "DRAFT / MOMENTUM", .30, .63, 112, [50, 53, 46, 48], [0, 3, 7], ["bp", "game"], ["BP", "律动"]),
    ("opening", "踏入峡谷", "下一段故事，即将由你开启。", "RIFT / OPENING", .50, .68, 120, [48, 43, 45, 41], [0, 4, 7], ["game"], ["开场", "明亮"]),
    ("calm", "河道微光", "稳稳向前，风会带来答案。", "RIFT / EXPLORATION", .25, .30, 96, [48, 45, 41, 43], [0, 4, 7], ["game", "client"], ["发育", "舒缓"]),
    ("combat", "交锋回响", "让每一个节拍，都落在此刻。", "RIFT / CONFLICT", .15, .85, 128, [45, 41, 48, 43], [0, 3, 7], ["game"], ["交锋", "高能量"]),
    ("danger", "逆风之刃", "在紧张的脉搏里，守住下一步。", "RIFT / TENSION", -.50, .90, 128, [38, 39, 38, 43], [0, 3, 6], ["game"], ["紧张", "低血量"]),
    ("triumph", "破晓时分", "这一刻，值得被听见。", "RIFT / BREAKTHROUGH", .80, .85, 120, [48, 55, 53, 55], [0, 4, 7], ["game"], ["突破", "积极"]),
    ("rest", "重整旗鼓", "短暂休整，为下一次出发。", "RIFT / RECOVERY", -.20, .22, 80, [45, 41, 43, 40], [0, 3, 7], ["game", "client"], ["休整", "低能量"]),
]


def synth(spec, index):
    key, title, subtitle, category, valence, energy, bpm, roots, intervals, stages, tags = spec
    beat = 60 / bpm
    duration = 32 * beat  # Exactly eight bars, so transport loops stay in tempo.
    samples = array("f", [0]) * round(duration * RATE)
    rng = random.Random(index + 2026)
    def tone(start, length, midi, amp, style="pluck"):
        freq = 440 * 2 ** ((midi - 69) / 12)
        begin, count = round(start * RATE), round(length * RATE)
        for j in range(count):
            t = j / RATE
            attack = min(1, t / .018)
            release = min(1, (length-t) / .08)
            envelope = attack * release * (math.exp(-t * (3 if style=="pluck" else .35)))
            signal = math.sin(2*math.pi*freq*t) + .18 * math.sin(4*math.pi*freq*t)
            samples[(begin+j)%len(samples)] += amp*signal*envelope
    for bar in range(8):
        root = roots[(bar//2)%4]
        for interval in intervals:
            tone(bar*4*beat,4*beat,root+interval,.055,"pad")
        for step in range(8):
            note = root+12+intervals[[0,1,2,1,0,2,1,2][step]]
            tone((bar*4+step*.5)*beat,beat*.8,note,.06+energy*.035)
        if energy > .4:
            for step in (0,1.5,2,3.5):
                tone((bar*4+step)*beat,beat*.6,root-12,.12)
    # Soft kick, clap and hats; no copied audio assets.
    for eighth in range(64):
        start=round(eighth*.5*beat*RATE)
        if energy>.4:
            for j in range(round(.07*RATE)):
                t=j/RATE
                samples[(start+j)%len(samples)]+=(rng.random()*2-1)*math.exp(-t*90)*(.035+energy*.035)
        if eighth%2==0 and energy>.5:
            for j in range(round(.22*RATE)):
                t=j/RATE
                samples[(start+j)%len(samples)]+=math.sin(2*math.pi*(52*t+5*(1-math.exp(-25*t))))*math.exp(-t*22)*.22*energy
        if eighth%8 in (2,6) and energy>.7:
            for j in range(round(.12*RATE)):
                t=j/RATE
                samples[(start+j)%len(samples)]+=(rng.random()*2-1)*math.exp(-t*40)*.08
    peak=max(abs(v) for v in samples) or 1
    pcm=array("h",(round(max(-1,min(1,value/peak*.70))*32767) for value in samples))
    if sys.byteorder!="little":pcm.byteswap()
    path=ROOT/"music"/(key+".wav")
    with wave.open(str(path),"wb") as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(RATE);out.writeframes(pcm.tobytes())
    return {"id":key,"title":title,"subtitle":subtitle,"category":category,"valence":valence,
            "arousal":energy,"bpm":bpm,"stages":stages,"tags":tags,"file":path.name,
            "duration":round(duration,3),"source":"RiftDJ procedural synthesis", "emotion_source":"manual"}


def main():
    (ROOT/"music").mkdir(exist_ok=True)
    catalog=[]
    for i,spec in enumerate(SPECS):
        catalog.append(synth(spec,i));print("Generated",spec[0])
    (ROOT/"music"/"library.json").write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__":main()
