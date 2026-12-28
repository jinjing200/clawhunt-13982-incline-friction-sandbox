// 全局常量（原型 v0.3：只放了一部分，颜色/限值/批量常量等按设计规格补齐）
export const G = 9.81;
export const DT = 0.001;
export const T_MAX = 4.0;

export const DEFAULTS = { thetaDeg: 30, muS: 0.60, muK: 0.45, m: 2.0, v0: 0, seed: 20261228, t: 0 };

export const COLORS = {
  bg: '#f8fafc',
  ramp: '#334155',
  block: '#f59e0b',
  gravity: '#94a3b8',
};

export const STAGE = { width: 960, height: 600 };

export const LAYOUT = {
  footX: 120, footY: 500,
  slopeLenPx: 640,
  startS: 320,
  pxPerM: 120,
  blockW: 56, blockH: 36,
};
