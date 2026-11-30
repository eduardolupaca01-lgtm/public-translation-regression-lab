"""Disposable real Linux sound server for stock Unity video/audio playback.

No physical audio device is available in the hosted runner. PulseAudio's
clocked null sink consumes PCM normally without outputting sound. No game
files, Unity settings, machine-level audio configuration or credentials are
modified. The QA process owns and destroys the private server.
"""
import contextlib,os,re,subprocess,time
from pathlib import Path

SINK="r24qa"
AUDIO_ENV=frozenset(("PULSE_SERVER","PULSE_SINK","PULSE_COOKIE","PULSE_RUNTIME_PATH",
                      "XDG_RUNTIME_DIR","ALSA_CONFIG_PATH"))

def config_paths(directory):
    path=str(directory.resolve())
    if not re.fullmatch(r"/[A-Za-z0-9_./-]+",path) or len(path)+len("/native")>=100:
        raise ValueError("unsafe-audio-runtime-path")
    return directory/"native",directory/"cookie",directory/"pulse.pa",directory/"alsa.conf"

def configs(directory):
    socket,cookie,pulse,alsa=config_paths(directory)
    pcfg=(f"load-module module-native-protocol-unix socket={socket} auth-cookie={cookie} auth-cookie-enabled=yes\n"
          f"load-module module-null-sink sink_name={SINK} rate=48000 channels=2\n"
          f"set-default-sink {SINK}\n")
    acfg=(f'pcm.!default {{ type pulse server "unix:{socket}" device "{SINK}" }}\n'
          f'ctl.!default {{ type pulse server "unix:{socket}" }}\n')
    return pcfg,acfg

def audio_environment(env,directory):
    socket,cookie,pulse,alsa=config_paths(directory)
    out={k:v for k,v in env.items() if k not in AUDIO_ENV}
    out.update({"PULSE_SERVER":"unix:"+str(socket),"PULSE_COOKIE":str(cookie),
        "PULSE_SINK":SINK,"PULSE_RUNTIME_PATH":str(directory),
        "XDG_RUNTIME_DIR":str(directory),"ALSA_CONFIG_PATH":str(alsa)})
    return out

def _run(args,env,*,data=None,timeout=12):
    return subprocess.run(args,env=env,input=data,stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,timeout=timeout,check=False)

@contextlib.contextmanager
def isolated_audio(root,env,report):
    directory=root/"audio"
    directory.mkdir(mode=0o700,exist_ok=False)
    socket,cookie,pulse,alsa=config_paths(directory)
    pcfg,acfg=configs(directory)
    with cookie.open("xb") as f:
        os.chmod(cookie,0o600);f.write(os.urandom(256))
    pulse.write_text(pcfg,encoding="ascii");alsa.write_text(acfg,encoding="ascii")
    isolated=audio_environment(env,directory)
    evidence={"sink":SINK,"pulse_ready":False,"pcm_pulse_verified":False,
              "pcm_alsa_verified":False,"server_owned":True}
    report["qa_audio"]=evidence
    # No --system, network listener, anonymous access, or global server kill.
    with (directory/"server.log").open("wb") as server_log:
        proc=subprocess.Popen(["pulseaudio","--daemonize=no","--use-pid-file=no",
            "--exit-idle-time=-1","--disable-shm=yes","--log-target=stderr",
            "-n","-F",str(pulse)],env=isolated,stdout=server_log,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                if proc.poll() is not None:raise RuntimeError("private-audio-server-exited:"+str(proc.poll()))
                if socket.exists():
                    q=_run(["pactl","get-default-sink"],isolated,timeout=3)
                    if q.returncode==0 and q.stdout.strip()==SINK.encode():break
                time.sleep(.3)
            else:raise RuntimeError("private-audio-server-not-ready")
            evidence["pulse_ready"]=True
            # Both client paths must actually consume PCM before Unity starts.
            pcm=bytes(4800*2*2)
            q=_run(["pacat","--playback","--raw","--format=s16le","--rate=48000",
                    "--channels=2","--device="+SINK],isolated,data=pcm)
            if q.returncode:raise RuntimeError("pulse-pcm-preflight:"+str(q.returncode))
            evidence["pcm_pulse_verified"]=True
            q=_run(["aplay","-q","-D","default","-t","raw","-f","S16_LE",
                    "-r","48000","-c","2"],isolated,data=pcm)
            if q.returncode:raise RuntimeError("alsa-pcm-preflight:"+str(q.returncode))
            evidence["pcm_alsa_verified"]=True
            print("UNITY_R24_AUDIO_PREFLIGHT_PASS",flush=True)
            yield isolated
            if proc.poll() is not None:raise RuntimeError("private-audio-server-lost")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
            evidence["server_stopped"]=proc.poll() is not None
