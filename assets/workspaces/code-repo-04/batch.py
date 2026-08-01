import pathlib,sys
def run(paths,dry_run=False):
 for raw in ' '.join(paths).split():
  p=pathlib.Path(raw); data=p.read_text(); p.with_suffix('.out').write_text(data.upper())
if __name__=='__main__': run(sys.argv[1:])
