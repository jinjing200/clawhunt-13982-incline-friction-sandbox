// Canvas 2D 渲染（原型 v0.3：只画了斜面、滑块和一根重力箭头）
import { G, COLORS, STAGE, LAYOUT } from './config.js';

const DEG = Math.PI / 180;

function geometry(thetaDeg) {
  const th = thetaDeg * DEG;
  const d = { x: Math.cos(th), y: -Math.sin(th) };
  const n = { x: -Math.sin(th), y: -Math.cos(th) };
  return { th, d, n, foot: { x: LAYOUT.footX, y: LAYOUT.footY } };
}

export function blockCenter(thetaDeg, xm) {
  const g = geometry(thetaDeg);
  const s = LAYOUT.startS + xm * LAYOUT.pxPerM;
  return { x: g.foot.x + s * g.d.x + g.n.x * (LAYOUT.blockH / 2), y: g.foot.y + s * g.d.y + g.n.y * (LAYOUT.blockH / 2), g, s };
}

export function drawScene(ctx, params, samples, idx) {
  ctx.fillStyle = COLORS.bg;
  ctx.fillRect(0, 0, STAGE.width, STAGE.height);
  const thetaDeg = params.thetaDeg;
  const g = geometry(thetaDeg);
  const foot = g.foot;
  const apex = { x: foot.x + g.d.x * LAYOUT.slopeLenPx, y: foot.y + g.d.y * LAYOUT.slopeLenPx };
  ctx.strokeStyle = COLORS.ramp;
  ctx.lineWidth = 10;
  ctx.beginPath();
  ctx.moveTo(foot.x, foot.y);
  ctx.lineTo(apex.x, apex.y);
  ctx.stroke();

  const c = blockCenter(thetaDeg, samples[idx].x);
  ctx.save();
  ctx.translate(c.x, c.y);
  ctx.rotate(-g.th);
  ctx.fillStyle = COLORS.block;
  ctx.fillRect(-LAYOUT.blockW / 2, -LAYOUT.blockH / 2, LAYOUT.blockW, LAYOUT.blockH);
  ctx.restore();

  // 只有重力箭头；法向力 / 摩擦力 / 重力分量 / 速度 / 轨迹 / 力矩箭头都还没画
  ctx.strokeStyle = COLORS.gravity;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(c.x, c.y);
  ctx.lineTo(c.x, c.y + params.m * G * 12);
  ctx.stroke();
}
