// 入口（原型 v0.3：不做 URL 深链、改滑块不重算、按钮大多没接线、批量自检没做）
import { T_MAX, DEFAULTS } from './config.js';
import { simulate } from './physics.js';
import { drawScene } from './render.js';
import { renderChart } from './chart.js';

const $ = (id) => document.querySelector('[data-testid="' + id + '"]');
const app = $('app');

const P = { thetaDeg: DEFAULTS.thetaDeg, muS: DEFAULTS.muS, muK: DEFAULTS.muK, v0: DEFAULTS.v0, m: DEFAULTS.m, seed: DEFAULTS.seed };
let series = simulate(P);

// 滑块只改标签文字，不重算
$('slider-theta').addEventListener('input', (e) => { $('out-theta').textContent = Number(e.target.value).toFixed(1) + '°'; });
$('slider-mus').addEventListener('input', (e) => { $('out-mus').textContent = Number(e.target.value).toFixed(2); });
$('slider-muk').addEventListener('input', (e) => { $('out-muk').textContent = Number(e.target.value).toFixed(2); });
$('slider-v0').addEventListener('input', (e) => { $('out-v0').textContent = Number(e.target.value).toFixed(1); });
$('slider-m').addEventListener('input', (e) => { $('out-m').textContent = Number(e.target.value).toFixed(1); });

$('select-mode').addEventListener('change', (e) => {
  app.dataset.mode = e.target.value;
  $('batch-panel').hidden = (e.target.value !== 'batch');
});

drawScene($('stage').getContext('2d'), P, series.samples, 0);
renderChart(P, series.samples);
app.dataset.ready = '1';
