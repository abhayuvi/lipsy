import { useEffect, useRef } from "react";
import { useRecorder } from "../hooks/useRecorder";

export function Recorder({ maxSeconds, onDone }: { maxSeconds: number; onDone: (f: File) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const r = useRecorder(maxSeconds, onDone);

  useEffect(() => {
    if (video.current) video.current.srcObject = r.stream;
  }, [r.stream]);

  return (
    <div className="recorder">
      {r.stream ? (
        <>
          <video ref={video} autoPlay muted playsInline className="preview mirrored" />
          <div className="row">
            {r.recording ? (
              <button className="danger" onClick={r.stop}>
                Stop ({Math.floor(r.seconds)}s / {maxSeconds}s)
              </button>
            ) : (
              <>
                <button onClick={r.start}>Start recording</button>
                <button className="ghost" onClick={r.closeCamera}>Close camera</button>
              </>
            )}
          </div>
        </>
      ) : (
        <button onClick={r.openCamera}>Open camera</button>
      )}
      {r.error && <p className="error">{r.error}</p>}
    </div>
  );
}
