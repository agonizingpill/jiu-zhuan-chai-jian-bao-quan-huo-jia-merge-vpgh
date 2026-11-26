import {request} from './api.js';
import {actionForm} from './controls.js';
import {el} from './dom.js';
import {dataView, status, titleBlock} from './widgets.js';

export function workspace(root, role, page) {
  const panel = el('section', {class:'ledger', 'aria-label':page.caption});
  const pileSummary = status('', 'pile-summary');
  const refresh = async () => {
    try {
      const rows = await request(page.path);
      const views = [el('h2',{},page.caption)];
      if (page.summaryPath) {
        try {
          const pile = await request(page.summaryPath);
          pileSummary.textContent = `待认领堆 ${pile.count ?? pile.stack_count ?? 0} 垛 · ${pile.pieces ?? pile.pending_pieces ?? 0} 块砖；已入账 ${pile.accounted_pieces ?? 0} 块砖、${pile.receipt_count ?? 0} 份回执。`;
        } catch {
          pileSummary.textContent = '';
        }
      }
      views.push(pileSummary, dataView(rows, page.columns,page.view));
      panel.replaceChildren(...views);
    } catch (error) { panel.replaceChildren(status(error.message,'error')); }
  };
  const actions = page.actions.filter(x => x.roles.includes(role));
  root.replaceChildren(titleBlock(page.module, page.title, page.detail),
    el('div',{class:'work '+page.layout},panel,
      actions.length ? el('section',{class:'actions'},actions.map(x => actionForm(x, refresh))) : null));
  return refresh();
}
