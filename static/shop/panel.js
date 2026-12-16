'use strict';
(() => {
 const cover = document.querySelector('input[type=file][name=image]');
 const image = document.querySelector('#cp-cover-preview');
 const empty = document.querySelector('#cp-cover-empty');
 let previousUrl = '';
 let currentSrc = image?.getAttribute('src') || '';
 function updateCover() {
  if (previousUrl) URL.revokeObjectURL(previousUrl);
  previousUrl = '';
  const file = cover?.files?.[0];
  if (file && file.size <= 5*1024*1024 && ['image/jpeg','image/png','image/webp'].includes(file.type)) previousUrl = URL.createObjectURL(file);
  const clear = document.querySelector('input[name=image-clear]')?.checked;
  const src = previousUrl || (clear ? '' : currentSrc);
  if (!image || !empty) return;
  if (src) image.src = src;
  else image.removeAttribute('src');
  image.hidden = !src;
  empty.hidden = Boolean(src);
 }
 cover?.addEventListener('change',updateCover);
 document.querySelector('input[name=image-clear]')?.addEventListener('change',updateCover);
 addEventListener('pagehide',()=>{if(previousUrl)URL.revokeObjectURL(previousUrl)});
 const category = document.querySelector('.cp-edit-form select[name=category]');
 const cash = document.querySelector('[data-cash-fields]');
 function showCash() {
  if (!category || !cash) return;
  cash.hidden = category.value !== 'cash' && !cash.querySelector('.errorlist');
 }
 category?.addEventListener('change',showCash);
 showCash();
})();