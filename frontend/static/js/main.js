'use strict';
// Render ticket menus under body, outside overflow-clipped responsive tables.
// This intentionally uses no Bootstrap dropdown handler or CDN dependency.
let activeTicketMenu = null;
function closeTicketMenu(restoreFocus = false) {
  if (!activeTicketMenu) return;
  const {button, menu, home} = activeTicketMenu;
  menu.classList.remove('show', 'ticket-menu-floating');
  menu.removeAttribute('style');
  home.appendChild(menu);
  button.setAttribute('aria-expanded', 'false');
  activeTicketMenu = null;
  if (restoreFocus) button.focus();
}
function positionTicketMenu() {
  if (!activeTicketMenu) return;
  const {button, menu} = activeTicketMenu;
  const rect = button.getBoundingClientRect();
  const margin = 8;
  menu.style.maxHeight = `${Math.max(0, window.innerHeight - margin * 2)}px`;
  const width = menu.offsetWidth, height = menu.offsetHeight;
  const left = Math.max(margin, Math.min(rect.right - width, window.innerWidth - width - margin));
  const below = rect.bottom + 6;
  const top = below + height <= window.innerHeight - margin ? below : Math.max(margin, rect.top - height - 6);
  menu.style.left = `${left}px`;
  menu.style.top = `${top}px`;
}
document.querySelectorAll('[data-ticket-menu]').forEach(button => {
  button.addEventListener('click', () => {
    if (activeTicketMenu?.button === button) { closeTicketMenu(); return; }
    closeTicketMenu();
    const menu = document.getElementById(button.dataset.ticketMenu);
    const home = menu.parentElement;
    document.body.appendChild(menu);
    menu.classList.add('show', 'ticket-menu-floating');
    button.setAttribute('aria-expanded', 'true');
    activeTicketMenu = {button, menu, home};
    positionTicketMenu();
    menu.querySelector('.dropdown-item')?.focus();
  });
});
document.addEventListener('click', event => {
  if (activeTicketMenu && !activeTicketMenu.menu.contains(event.target) && !activeTicketMenu.button.contains(event.target)) closeTicketMenu();
});
document.addEventListener('keydown', event => {
  if (!activeTicketMenu) return;
  if (event.key === 'Escape') { event.preventDefault(); closeTicketMenu(true); }
  else if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
    event.preventDefault();
    const items = [...activeTicketMenu.menu.querySelectorAll('.dropdown-item')];
    const index = items.indexOf(document.activeElement);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
    items[next]?.focus();
  }
});
document.addEventListener('focusin', event => {
  if (activeTicketMenu && !activeTicketMenu.menu.contains(event.target) && event.target !== activeTicketMenu.button) closeTicketMenu();
});
window.addEventListener('resize', positionTicketMenu);
document.addEventListener('scroll', event => {
  if (activeTicketMenu && !activeTicketMenu.menu.contains(event.target)) closeTicketMenu();
}, true);
document.addEventListener('keydown', event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    const search = document.getElementById('global-search');
    if (search) { event.preventDefault(); search.focus(); }
  }
});
document.getElementById('sidebar-toggle')?.addEventListener('click', event => {
  const collapsed = document.body.classList.toggle('sidebar-collapsed');
  event.currentTarget.setAttribute('aria-expanded', String(!collapsed));
  event.currentTarget.setAttribute('aria-label', collapsed ? 'Expand navigation' : 'Collapse navigation');
});
document.querySelectorAll('[data-password-toggle]').forEach(button => {
  button.addEventListener('click', () => {
    const input = document.getElementById(button.dataset.passwordToggle);
    input.type = input.type === 'password' ? 'text' : 'password';
    button.setAttribute('aria-label', input.type === 'password' ? 'Show password' : 'Hide password');
  });
});
document.querySelectorAll('form[method="post"]').forEach(form => {
  form.addEventListener('submit', event => {
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) { event.preventDefault(); return; }
    const button = event.submitter;
    if (button) { button.disabled = true; button.textContent = 'Please wait…'; }
  });
});
const input = document.getElementById('image');
const preview = document.getElementById('image-preview');
let imageURL;
function showPreview() {
  if (imageURL) URL.revokeObjectURL(imageURL);
  const file = input?.files[0];
  if (!file || !preview) { if (preview) preview.hidden = true; return; }
  if (file.size > 1024 * 1024) { input.setCustomValidity('Choose an image no larger than 1 MB.'); input.reportValidity(); preview.hidden = true; return; }
  input.setCustomValidity(''); imageURL = URL.createObjectURL(file);
  preview.querySelector('img').src = imageURL; preview.hidden = false;
}
input?.addEventListener('change', showPreview);
document.getElementById('remove-image')?.addEventListener('click', () => { input.value = ''; input.setCustomValidity(''); showPreview(); });
document.querySelectorAll('[data-resolution-target]').forEach(select => {
  const container = document.getElementById(select.dataset.resolutionTarget);
  const textarea = container?.querySelector('textarea');
  function syncResolution() {
    const show = select.value === 'Resolved';
    if (container) container.hidden = !show;
    if (textarea) textarea.required = show;
  }
  syncResolution();
  select.addEventListener('change', syncResolution);
});
const zone = document.querySelector('.upload-zone');
zone?.addEventListener('dragover', event => { event.preventDefault(); zone.classList.add('dragging'); });
zone?.addEventListener('dragleave', () => zone.classList.remove('dragging'));
zone?.addEventListener('drop', event => { event.preventDefault(); zone.classList.remove('dragging'); if (event.dataTransfer.files.length) { input.files = event.dataTransfer.files; showPreview(); } });
