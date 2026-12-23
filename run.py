import sys

if __name__ == "__main__":
    if sys.argv[1:] == ['--install-model']:
        from riftdj.model_setup import main
    else:
        from riftdj.server import main
    raise SystemExit(main())
