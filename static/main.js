/* Portal SGI uses no third-party tracking or CDN assets. */
document.addEventListener('DOMContentLoaded', () => {
  const menu = document.getElementById('toggle-menu');
  if (menu) menu.addEventListener('click', () => {
    const expanded = document.querySelector('.sidebar').classList.toggle('mobile-open');
    menu.setAttribute('aria-expanded', expanded ? 'true' : 'false');
  });
  const current = window.location.pathname;
  document.querySelectorAll('.navitem').forEach(link => {
    const target = new URL(link.href).pathname;
    if ((target === current) || (target !== '/' && current.startsWith(target + '/'))) {
      link.setAttribute('aria-current', 'page');
      link.style.background = '#284b6b'; link.style.color = '#fff';
    }
  });
});
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.conditional-form').forEach(form => {
    const apply = () => {
      form.querySelectorAll('[data-condition-field]').forEach(label => {
        const source = form.elements.namedItem(label.dataset.conditionField);
        const visible = !!source && !source.disabled && source.value === label.dataset.conditionValue;
        label.hidden = !visible;
        label.querySelectorAll('input,select,textarea').forEach(field => {
          field.disabled = !visible;
          field.required = visible && field.dataset.required === 'true';
        });
      });
    };
    form.addEventListener('change', apply); apply();
  });
});
// Progress page only: no reload while user is editing a form.
document.addEventListener('DOMContentLoaded', () => {
  if (document.querySelector('[data-job-running]')) setTimeout(() => window.location.reload(), 3500);
});
// Local data profiling: only the authenticated application's own endpoint is queried.
document.addEventListener('DOMContentLoaded', () => {
  const mapper = document.querySelector('[data-metric-mapper]');
  if (!mapper) return;
  const select = mapper.querySelector('[name="metric_document_id"]');
  const sheet = mapper.querySelector('[name="metric_sheet"]');
  const status = mapper.querySelector('[data-profile-status]');
  let generation = 0;
  const fill = (id, values) => {
    const target = document.getElementById(id);
    target.replaceChildren(...values.map(value => { const option = document.createElement('option'); option.value = value; return option; }));
  };
  const load = async () => {
    const mine = ++generation;
    if (select.value === '0') { status.textContent = 'Nenhuma planilha selecionada.'; return; }
    status.textContent = 'Identificando colunas…';
    const docCheck = [...mapper.closest('form').querySelectorAll('[name="document_ids"]')].find(el => el.value === select.value);
    if (docCheck) docCheck.checked = true;
    try {
      const url = `/empresas/${encodeURIComponent(mapper.dataset.company)}/documentos/${encodeURIComponent(select.value)}/colunas?sheet=${encodeURIComponent(sheet.value)}`;
      const response = await fetch(url, {credentials:'same-origin'});
      if (!response.ok) throw new Error('Não foi possível identificar colunas. Confira o arquivo e a aba.');
      const data = await response.json();
      if (mine !== generation) return;
      fill('metric-sheets', data.sheets);
      const periods = data.columns.filter(c=>c.period).map(c=>c.name);
      const numbers = data.columns.filter(c=>c.numeric).map(c=>c.name);
      fill('metric-periods', periods.length ? periods : data.columns.map(c=>c.name));
      fill('metric-numbers', numbers.length ? numbers : data.columns.map(c=>c.name));
      const periodField = mapper.querySelector('[name="metric_period_col"]');
      if (periods.length === 1 && !periodField.value) periodField.value = periods[0];
      status.textContent = `${data.rows} registros. Colunas identificadas: ${data.columns.map(c=>c.name).join(', ')}. Confira o significado antes de calcular.`;
    } catch (e) { if (mine === generation) status.textContent = e.message; }
  };
  select.addEventListener('change', () => { sheet.value=''; mapper.querySelectorAll('[name="metric_period_col"],[name="metric_value_col"],[name="metric_denominator_col"]').forEach(el=>el.value=''); load(); });
  mapper.querySelector('[data-load-columns]').addEventListener('click', load);
});
