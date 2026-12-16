'use strict';
(() => {
  const $ = (selector) => document.querySelector(selector);
  const returnFocus = new WeakMap();
  function openDialog(button) {
    const dialog = document.getElementById(button.dataset.dialog);
    if (!dialog || dialog.open) return;
    const previous = button.closest('dialog[open]');
    returnFocus.set(dialog, (previous && returnFocus.get(previous)) || button);
    if (previous) previous.close();
    dialog.showModal();
    if (button.hasAttribute('aria-expanded')) button.setAttribute('aria-expanded','true');
  }
  document.querySelectorAll('dialog').forEach(dialog => {
    dialog.addEventListener('close', () => {
      document.querySelectorAll('button[data-dialog][aria-expanded]').forEach(button => {
        if (button.dataset.dialog === dialog.id) button.setAttribute('aria-expanded','false');
      });
      const focus = returnFocus.get(dialog);
      if (!document.querySelector('dialog[open]') && focus?.getClientRects().length) focus.focus({preventScroll:true});
    });
  });
  $('#mobile-more')?.addEventListener('click', e => {
    if (e.target.closest('a[href]')) e.currentTarget.close();
  });
  const layout = matchMedia('(max-width: 1024px), (max-width: 1400px) and (pointer: coarse)');
  layout.addEventListener('change', e => { if (!e.matches && $('#mobile-more')?.open) $('#mobile-more').close(); });
  $('#busca')?.addEventListener('change', e => {
    if (e.target.matches('input[type="radio"], select')) e.currentTarget.requestSubmit();
  });
  const normal = str => str.toLocaleLowerCase('pt-BR').normalize('NFD').replace(/[\u0300-\u036f]/g,'');
  $('#faq-search')?.addEventListener('input', e => {
    const matches = Array.from(document.querySelectorAll('#faq-list details')).filter(d => {
      d.hidden = !normal(d.textContent).includes(normal(e.target.value.trim()));
      return !d.hidden;
    });
    $('#faq-empty').hidden = Boolean(matches.length);
  });
  let timer;
  const toast = text => {
    const status = $('#feedback');
    status.hidden = false;
    status.textContent = text;
    clearTimeout(timer);
    timer = setTimeout(() => { status.hidden = true; }, 2800);
  };
  const formatter = new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'});
  const key = 'lgz-store-demo-v1';
  const items = new Map();
  try {
    const data = JSON.parse(localStorage.getItem(key) || '[]');
    if (Array.isArray(data)) for (const i of data.slice(0,100)) {
      if (typeof i.slug === 'string' && typeof i.name === 'string' && Number.isInteger(i.qty) && i.qty > 0 && i.qty <= 99 && Number.isInteger(i.cents) && i.cents >= 0) items.set(i.slug,i);
    }
  } catch {}
  const checkout = $('#cart-checkout');
  const pairs = () => [...items.values()].map(i => [i.slug, i.qty]);
  try {
    const receipt = JSON.parse($('#checkout-receipt')?.textContent || 'null');
    if (receipt && JSON.stringify(receipt) === JSON.stringify(pairs())) items.clear();
  } catch {}
  const element = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };
  function render() {
    const list = $('#cart-items');
    list.replaceChildren();
    let qty = 0, total = 0;
    for (const item of items.values()) {
      qty += item.qty;
      total += item.cents * item.qty;
      const line = element('div',null,'cart-line');
      const body = element('div',item.name);
      body.append(element('small',item.qty+' × '+formatter.format(item.cents/100)));
      const minus = element('button','−1','icon');
      minus.type = 'button';
      minus.setAttribute('aria-label','Retirar uma unidade de '+item.name);
      minus.onclick = () => {
        item.qty -= 1;
        if (!item.qty) items.delete(item.slug);
        render();
      };
      const remove = element('button','Tirar','icon');
      remove.type = 'button';
      remove.setAttribute('aria-label','Remover '+item.name+' do carrinho');
      remove.onclick = () => { items.delete(item.slug); render(); };
      line.append(body,minus,remove);
      list.append(line);
    }
    if (!qty) list.append(element('p','Seu carrinho está vazio.','subtle'));
    $('#cart-total').textContent = qty ? 'Subtotal estimado: '+formatter.format(total/100):'';
    if (checkout) {
      checkout.elements.items.value = JSON.stringify(pairs());
      checkout.querySelector('button').disabled = !qty || items.size > 20;
      $('#cart-limit-note').hidden = items.size <= 20;
    }
    document.querySelectorAll('[data-cart-count]').forEach(count => {
      count.textContent = qty > 99 ? '99+' : qty;
      count.hidden = !qty;
    });
    document.querySelectorAll('button[data-dialog="cart"]').forEach(button => {
      const detail = qty ? ' (' + qty + (qty === 1 ? ' item)' : ' itens)') : '';
      button.setAttribute('aria-label','Abrir carrinho' + detail);
    });
    try { localStorage.setItem(key,JSON.stringify([...items.values()])); } catch {}
  }
  document.addEventListener('click', e => {
    const b = e.target.closest('button[data-dialog],button[data-add],button[data-note]');
    if (!b) return;
    if (b.dataset.dialog) { openDialog(b); return; }
    if (b.dataset.note) { toast(b.dataset.note); return; }
    const {add:slug,name,price} = b.dataset;
    const cents = Number(price.replace(/[^0-9]/g,''));
    if (!Number.isSafeInteger(cents)) return;
    const item = items.get(slug) || { slug,name,cents,qty:0 };
    item.qty = Math.min(item.qty + 1,99);
    item.name = name;
    item.cents = cents;
    items.set(slug,item);
    render();
    toast(name+' no carrinho.');
  });
  render();
})();