import { useEffect, useRef } from 'react';

const POINT_COUNT = 1240;
const POINTS = Array.from({ length: POINT_COUNT }, (_, index) => {
  const y = 1 - 2 * (index + .5) / POINT_COUNT;
  const radius = Math.sqrt(1 - y * y);
  const angle = index * Math.PI * (3 - Math.sqrt(5));
  return [radius * Math.cos(angle), y, radius * Math.sin(angle)];
});

export default function Globe() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let width = 1;
    let height = 1;
    let pixelRatio = 1;
    let frame;
    let lastFrame = -Infinity;

    function draw(time) {
      if (!reducedMotion.matches) frame = requestAnimationFrame(draw);
      if (time - lastFrame < 30) return;
      lastFrame = time;
      ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
      ctx.clearRect(0, 0, width, height);
      const centerX = width * .57;
      const centerY = height * .51;
      const radius = Math.min(width * .31, height * .375);
      const spin = time * .00023;
      const tilt = .30;
      const glow = ctx.createRadialGradient(centerX, centerY, radius * .16, centerX, centerY, radius * 1.65);
      glow.addColorStop(0, 'rgba(80, 224, 154, .20)');
      glow.addColorStop(.62, 'rgba(41, 176, 116, .085)');
      glow.addColorStop(1, 'rgba(11, 40, 30, 0)');
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, width, height);

      for (let index = 0; index < 80; index++) {
        const x = ((index * 137.53 + 36) % 613) / 613 * width;
        const y = ((index * 79.37 + 8) % 417) / 417 * height;
        ctx.fillStyle = index % 9 === 0 ? 'rgba(175,255,219,.48)' : 'rgba(135,219,181,.17)';
        ctx.fillRect(x, y, index % 9 === 0 ? 2 : 1, 1);
      }

      const orbit = (angle, scale, opacity, satellite) => {
        ctx.save();
        ctx.translate(centerX, centerY);
        ctx.rotate(angle);
        const xRadius = radius * scale;
        const yRadius = radius * .46 * scale;
        ctx.beginPath();
        ctx.ellipse(0, 0, xRadius, yRadius, 0, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(143, 255, 193, ${opacity})`;
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(Math.cos(satellite) * xRadius, Math.sin(satellite) * yRadius, 3, 0, Math.PI * 2);
        ctx.fillStyle = '#c2ff9d';
        ctx.shadowColor = '#8bffb7';
        ctx.shadowBlur = 13;
        ctx.fill();
        ctx.restore();
      };

      orbit(-.35, 1.57, .20, spin * 2.1 + 3.7);
      orbit(.55, 1.35, .14, -spin * 1.6 + .25);
      const rotated = POINTS.map(([x, y, z]) => {
        const nx = x * Math.cos(spin) + z * Math.sin(spin);
        const spinZ = z * Math.cos(spin) - x * Math.sin(spin);
        return [nx, y * Math.cos(tilt) - spinZ * Math.sin(tilt), y * Math.sin(tilt) + spinZ * Math.cos(tilt)];
      }).sort((first, second) => first[2] - second[2]);
      for (const [x, y, z] of rotated) {
        const perspective = 3.6 / (3.6 - z);
        const intensity = z < 0 ? .07 : .37 + z * .58;
        const size = z < 0 ? .64 : .7 + z * .72;
        ctx.beginPath();
        ctx.arc(centerX + x * radius * perspective, centerY + y * radius * perspective, size, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${z > .58 ? '193, 255, 165' : '86, 229, 166'}, ${intensity})`;
        ctx.fill();
      }
    }

    const resize = new ResizeObserver(() => {
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(width * pixelRatio));
      canvas.height = Math.max(1, Math.round(height * pixelRatio));
      if (reducedMotion.matches) {
        lastFrame = -Infinity;
        draw(800);
      }
    });
    const restart = () => {
      cancelAnimationFrame(frame);
      lastFrame = -Infinity;
      draw(reducedMotion.matches ? 800 : performance.now());
    };
    resize.observe(canvas);
    reducedMotion.addEventListener('change', restart);
    restart();
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      reducedMotion.removeEventListener('change', restart);
    };
  }, []);

  return <canvas aria-hidden="true" className="hero-globe" ref={canvasRef} />;
}
