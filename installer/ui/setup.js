/* The setup window. It asks, passes on what was asked for, and shows how far it is; the work is in ../src. */
(() => {
  const { invoke, Channel } = window.__TAURI__.core;
  const { getCurrentWindow } = window.__TAURI__.window;
  const { open } = window.__TAURI__.dialog;
  const $ = (id) => document.getElementById(id);
  const me = getCurrentWindow();

  const mb = (bytes) => Math.round(bytes / 1e6);
  let folder = '';
  let going = false;

  function show(name) {
    for (const s of document.querySelectorAll('section')) s.hidden = s.id !== name;
    $(name).querySelector('h1').focus();
  }

  /* What each part does, and what it means to leave it out. */
  function explain() {
    const say = (id, on, off) => {
      $(`${id}-says`).textContent = $(id).checked ? on : off;
      $(`${id}-says`).classList.toggle('warn', !$(id).checked);
    };
    say('mirror',
      'Hides names and addresses before a message goes to a cloud model.',
      'Without it, names and addresses go to cloud models as you write them. Emails, cards and keys are still hidden.');
    say('memory',
      'Finds what you told Primnox by its meaning.',
      'Without them, memory is searched only by the same words.');
  }

  const STEP = {
    download: 'Downloading Primnox',
    install: 'Installing',
    memory: 'Getting the memory search models',
    mirror: 'Getting the Privacy Mirror model',
  };

  function tell(p) {
    if ($('doing').textContent !== STEP[p.step]) $('doing').textContent = STEP[p.step];
    // Files being put in place can't be stopped half way.
    $('cancel').hidden = p.step === 'install';
    // Primnox is there already: what is left can also be fetched by the app.
    $('cancel').textContent = p.step === 'download' ? 'Cancel' : 'Skip the rest';
    if (p.total) {
      const part = Math.min(1, p.came / p.total);
      $('progress').value = part * 100;
      $('level').style.top = `${100 - part * 100}%`;
      $('far').textContent = `${mb(p.came)} of ${mb(p.total)} MB`;
    } else {
      $('progress').removeAttribute('value');
      $('level').style.top = '45%';
      $('far').textContent = p.step === 'install' ? 'This takes a minute or two.' : `${mb(p.came || 0)} MB`;
    }
  }

  async function install() {
    going = true;
    show('going');
    tell({ step: 'download', came: 0 });
    const onProgress = new Channel();
    onProgress.onmessage = tell;
    try {
      const done = await invoke('install', {
        onProgress,
        wishes: {
          folder, desktop: $('desktop').checked, autostart: $('autostart').checked,
          mirror: $('mirror').checked, memory: $('memory').checked,
        },
      });
      $('done-says').textContent = done.missed.length
        ? `Version ${done.version} is installed. ${done.missed.length > 1 ? 'The models are' : `The ${done.missed[0] === 'mirror' ? 'Privacy Mirror model is' : 'memory search models are'}`} not here yet. Primnox gets the rest by itself when it needs it.`
        : `Version ${done.version} is installed.`;
      show('done');
    } catch (why) {
      $('why').textContent = typeof why === 'string' ? why : 'Something went wrong. Try again.';
      show('failed');
    } finally {
      going = false;
    }
  }

  async function useFolder(said) {
    try {
      folder = await invoke('check_folder', { folder: said });
      $('folder').textContent = folder;
      $('folder').title = folder;
      $('folder-fault').hidden = true;
    } catch (why) {
      $('folder-fault').textContent = why;
      $('folder-fault').hidden = false;
    }
  }

  $('mirror').onchange = explain;
  $('memory').onchange = explain;
  $('install').onclick = install;
  $('again').onclick = install;
  $('back').onclick = () => show('choose');
  $('cancel').onclick = () => invoke('stop');
  $('finish').onclick = () => me.close();
  $('minimise').onclick = () => me.minimize();
  $('close').onclick = async () => {
    // A half-finished download is thrown away first; an installation is left to finish.
    if (going) await invoke('stop');
    else me.close();
  };
  $('change').onclick = async () => {
    const said = await open({ directory: true, title: 'Where should Primnox go?' });
    if (said) await useFolder(said);
  };
  $('open').onclick = async () => {
    try {
      await invoke('open_primnox', { folder });
      me.close();
    } catch (why) {
      $('open-fault').textContent = why;
      $('open-fault').hidden = false;
    }
  };

  explain();
  invoke('start').then((s) => {
    $('mirror-size').textContent = `${mb(s.mirrorBytes) || 'about 370'} MB`;
    $('memory-size').textContent = `${mb(s.memoryBytes)} MB`;
    return useFolder(s.folder);
  });
})();
