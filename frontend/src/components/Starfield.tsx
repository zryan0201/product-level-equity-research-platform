import { useEffect, useRef } from "react";

// Lightweight animated star field on a canvas — parallax twinkle, no deps.
export default function Starfield() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    let raf = 0;
    let w = 0;
    let h = 0;
    let stars: { x: number; y: number; z: number; r: number; t: number }[] = [];

    function resize() {
      w = canvas.width = window.innerWidth;
      h = canvas.height = window.innerHeight;
      const count = Math.min(220, Math.floor((w * h) / 9000));
      stars = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        z: Math.random(),
        r: Math.random() * 1.3 + 0.2,
        t: Math.random() * Math.PI * 2,
      }));
    }
    resize();
    window.addEventListener("resize", resize);

    function draw() {
      ctx.clearRect(0, 0, w, h);
      for (const s of stars) {
        s.t += 0.02 + s.z * 0.02;
        const tw = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(s.t));
        const hue = s.z > 0.7 ? "180,210,255" : s.z > 0.4 ? "190,180,255" : "150,200,255";
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r * (0.6 + s.z), 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${hue},${tw * (0.5 + s.z * 0.5)})`;
        ctx.fill();
      }
      raf = requestAnimationFrame(draw);
    }
    draw();
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return (
    <>
      <div className="space-bg" />
      <canvas ref={ref} className="star-layer" />
    </>
  );
}
