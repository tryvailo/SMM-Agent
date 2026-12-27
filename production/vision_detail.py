"""Check late-frame details at source resolution before passing captions to the writer."""
import subprocess as sp

from . import frames, vision, transcribe


def positions(scenes):
    # The last frame and the sample nearest the last quarter boundary.
    times=[r['start'] for r in scenes]
    if len(times)<4 or times[-1]<3:
        return []
    return [min(times[:-1],key=lambda t:abs(t-.75*times[-1])),times[-1]]


def describe(path, times, runtime, work):
    python,model=runtime
    folder=work/'details'
    folder.mkdir(mode=0o700)
    result=dict(status='unavailable',scenes=[])
    try:
        # Use the same 4 fps stream and frame numbers as the motion scan.
        # Resize after the crop, retaining detail unavailable in thumbnails.
        indices=[round(t*frames.FPS) for t in times]
        select='+'.join(f'eq(n\\,{i})' for i in indices)
        vf=f'fps={frames.FPS},select={select},crop=min(iw\\,ih):min(iw\\,ih),scale=600:600'
        transcribe.tool(transcribe.ffmpeg(path)+['-an','-vf',vf,'-fps_mode','passthrough','-start_number','0',
                         '-frames:v',str(len(indices)),str(folder/'frame-%d.png')],90)
        command=[str(python),'-I','-B',str(vision.WORKER),str(model),
                 str(vision.LOCAL/'vision-cache'),str(folder),str(len(indices))]
        return dict(status='ok',scenes=vision.parse(transcribe.tool(command,500),indices))
    except sp.TimeoutExpired:
        return dict(result,status='timeout')
    except (OSError,sp.SubprocessError):
        return result
    except ValueError:
        return dict(result,status='invalid_response')


def combine(wide, detail):
    closeups={r['start']:r['text'] for r in detail['scenes']}
    scenes=[]
    for r in wide['scenes']:
        if r['start'] in closeups:
            r=dict(r,view='center',wide_text=r['text'],text=closeups[r['start']])
        scenes.append(r)
    return dict(wide,scenes=scenes,detail_status=detail['status'])
