const { contextBridge, ipcRenderer } = require('electron');

if (process.argv.includes('--raccoon-studio-byte')) {
  // The controller opens audio after the user clicks Start or Reconnect.
  window.addEventListener('click', event => {
    if (!event.isTrusted || !(event.target instanceof Element)) return;
    const button = event.target.closest('button');
    if (!button || button.disabled) return;
    if (button.id === 'reconnect' || (button.id === 'start' && document.getElementById('mic')?.checked)) {
      ipcRenderer.sendSync('studio:arm-byte-mic');
    }
  }, { capture: true });
} else {
  async function invoke(name, ...args) {
    const result = await ipcRenderer.invoke(`studio:${name}`, ...args);
    if (result.error) throw new Error(result.error);
    return result.value;
  }

  contextBridge.exposeInMainWorld('studio', {
    read: () => invoke('read'),
    action: (name, body = {}) => invoke('action', name, body),
    comparisonFrame: () => invoke('comparison-frame'),
    selectTab: (tab, bounds) => invoke('select-tab', tab, bounds),
  });
}
