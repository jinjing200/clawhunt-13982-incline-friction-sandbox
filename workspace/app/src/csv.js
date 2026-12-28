// CSV 导出（原型 v0.3：只有表头，没有数据行）
export const CSV_HEADER = 't,x,v,a,regime,f_actual,e_fric,ke,pe';

export function buildCsv(samples) {
  return CSV_HEADER + '\n';
}
