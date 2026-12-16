// Draw the cover at display resolution, only when the panel changes size.
const canvas = document.querySelector('.cover canvas');
const ctx = canvas.getContext('2d');
new ResizeObserver(() => {
  const {width, height} = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const scale = Math.min(devicePixelRatio, 2);
  canvas.width = width * scale;
  canvas.height = height * scale;
  ctx.scale(width * scale / 800, height * scale / 600);
  ctx.globalCompositeOperation = 'lighter';

  function wave(t, s, layer) {
    return layer
      ? 362 + 131*s - (91 + 55*s)*Math.sin(6*t - 3*s + 1.25) - 195*t*t
      : 328 + 205*s + (100 + 30*s)*Math.sin(5.7*t + 3*s - 1.1) - 220*t*t;
  }
  for (let layer = 0; layer < 2; layer++) {
    for (let row = 0; row <= 96; row++) {
      const s = row / 96;
      ctx.beginPath();
      for (let x = 0; x <= 800; x += 2) ctx.lineTo(x, wave(x/800, s, layer));
      ctx.strokeStyle = layer ? 'rgba(83,80,255,.42)' : 'rgba(42,148,255,.56)';
      ctx.lineWidth = .65;
      ctx.stroke();
      if (row % 2) continue;
      ctx.fillStyle = 'rgba(134,213,255,.64)';
      for (let x = row%4; x < 800; x += 7) {
        ctx.fillRect(x, wave(x/800, s, layer), 1.55, 1.55);
      }
    }
  }
  let seed = 17;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let i = 0; i < 650; i++) {
    const x = random()*800, y = random()*600;
    const r = random()**5 * 1.8 + .4;
    ctx.fillStyle = 'rgba(121,202,255,' + random()*.8 + ')';
    ctx.beginPath();
    ctx.arc(x,y,r,0,2*Math.PI);
    ctx.fill();
  }
}).observe(canvas);
