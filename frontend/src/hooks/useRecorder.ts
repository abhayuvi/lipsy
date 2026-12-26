import { useCallback, useEffect, useRef, useState } from "react";

const TYPES = ["video/mp4", "video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];

/** Webcam + microphone recording with an automatic stop at `maxSeconds`. */
export function useRecorder(maxSeconds: number, onDone: (file: File) => void) {
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number>();
  const mounted = useRef(true);
  const live = useRef<MediaStream | null>(null);

  const closeCamera = useCallback(() => {
    window.clearInterval(timer.current);
    live.current?.getTracks().forEach((t) => t.stop());
    live.current = null;
    setStream(null);
    setRecording(false);
  }, []);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      closeCamera();
    };
  }, [closeCamera]);

  const openCamera = async () => {
    setError("");
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" },
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (!mounted.current) return media.getTracks().forEach((t) => t.stop());
      live.current = media;
      setStream(media);
    } catch (e) {
      setError(`Could not open camera: ${(e as Error).message}`);
    }
  };

  const stop = useCallback(() => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  const start = () => {
    if (!stream) return;
    const mimeType = TYPES.find((t) => MediaRecorder.isTypeSupported(t));
    const chunks: Blob[] = [];
    const active = new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 8_000_000 });
    active.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    active.onstop = () => {
      if (!mounted.current) return;
      const type = active.mimeType.split(";")[0];
      const extension = type === "video/mp4" ? "mp4" : "webm";
      closeCamera();
      onDone(new File(chunks, `recording-${Date.now()}.${extension}`, { type }));
    };
    recorder.current = active;
    active.start(1000);
    setRecording(true);
    setSeconds(0);
    const began = Date.now();
    timer.current = window.setInterval(() => {
      const elapsed = (Date.now() - began) / 1000;
      setSeconds(elapsed);
      if (elapsed >= maxSeconds) stop();
    }, 200);
  };

  return { stream, recording, seconds, error, openCamera, closeCamera, start, stop };
}
