// 斜面摩擦物理核心（原型 v0.3 —— 半成品：没有静摩擦判定、没有回转滑落、没有批量场景生成）
import { G, DT, T_MAX } from './config.js';

export { G, DT };

/** 数值仿真（原型）：固定步长半隐式欧拉。 */
export function simulate(params, tMax = T_MAX) {
  const thetaDeg = params.thetaDeg, muK = params.muK, m = params.m, muS = params.muS;
  const th = thetaDeg * Math.PI / 180;
  const s = Math.sin(th), c = Math.cos(th);
  const dt = DT;
  const n = Math.round(tMax / dt);
  const samples = new Array(n + 1);
  // TODO: 初始速度的随机抖动不该存在（确定性契约要求同参数同结果）
  let v = params.v0 + (Math.random() - 0.5) * 0.05;
  let x = 0, eFric = 0;
  let tStop = null, xStop = null, slides = false;

  for (let i = 0; i <= n; i++) {
    const a = v === 0 ? -G * (s - muK * c) : -G * s - Math.sign(v) * muK * G * c;
    samples[i] = {
      t: i * dt, x, v, a, regime: v > 0 ? 'up' : (v < 0 ? 'down' : 'static'),
      f: muK * m * G, fMax: muS * m * G, normal: m * G,
      eFric, ke: 0.5 * m * v * v, pe: m * G * x * s,
    };
    if (i === n) break;
    if (v === 0 && i > 0 && tStop === null && s / c <= muS) { tStop = i * dt; xStop = x; }
    const dx = v * dt + 0.5 * a * dt * dt;
    x += dx; eFric += muK * m * G * Math.abs(dx);
    v = v + a * dt;
    if (v < 0 && samples[i].v > 0) { v = 0; }   // 原型的停止处理：上行到顶就粘住，不回转
    if (v !== 0) slides = true;
  }
  return { samples, tStop, xStop, slides };
}

/** 解析解（原型：占位，未实现） */
export function analyticAt(params, t) {
  return { x: 0, v: 0, a: 0, regime: 'static', tStop: null, xStop: null, slides: false };
}

/** 批量自检场景生成（原型：占位，未实现） */
export function generateScenarios(seed, count = 24) {
  return [];
}
