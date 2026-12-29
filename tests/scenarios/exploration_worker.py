"""CLI compatibility for isolated upstream exploration verification."""
import sys,json,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.upstream import run_worker

def main():
    parser=argparse.ArgumentParser(description='Historical exploration, espionage and social worker')
    parser.add_argument('mode',choices=['map','spy','social','vote'])
    parser.add_argument('value')
    parser.add_argument('extra',nargs='*',help='Additional member IDs and votes for vote mode')
    parser.add_argument('--spy-profile',choices=['historical','council'],default='historical')
    parser.add_argument('--source-root',type=Path,required=True)
    args=parser.parse_args()
    if args.mode=='vote' and len(args.extra)!=5:parser.error('vote requires three member IDs and three votes')
    if args.mode!='vote' and args.extra:parser.error('Unexpected positional arguments')
    print(json.dumps(run_worker(args.source_root,'historical_exploration',dict(mode=args.mode,
        value=args.value,extra=args.extra,spy_profile=args.spy_profile))))

if __name__=='__main__':
    main()
