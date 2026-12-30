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
    $('ink').hidden = name !== 'going' && name !== 'done';
    if (name === 'done') inInk($('done').querySelector('h1').textContent, $('done-says').textContent);
    $(name).querySelector('h1').focus();
  }

  /* What each part does, and what it means to leave it out. */
  function explain() {
    const say = (id, on, off, loss) => {
      const wanted = $(id).checked;
      $(`${id}-says`).textContent = wanted ? on : off;
      $(`${id}-says`).classList.toggle('loss', loss && !wanted);
      window.liquid.choose(id, wanted);
    };
    say('mirror',
      'Hides names, cards and keys from cloud models. Pictures can\u2019t be sent to them while it is on.',
      'Messages go to cloud models as you write them. You can add this later.', false);
    say('memory',
      'Finds what you told Primnox by its meaning.',
      'Memory is searched only by the same words. You can add this later.', false);
  }

  const STEP = {
    download: 'Downloading Primnox',
    install: 'Installing Primnox',
    memory: 'Adding memory search',
    mirror: 'Adding the Privacy Mirror',
  };
  const size = { app: 300e6, memory: 0, mirror: 0 };   // the app's is learnt when its download starts

  /* The window fills with everything that was chosen: Primnox first, then each part on top of it. */
  function pour(step, came) {
    const parts = ['app', 'memory', 'mirror'].filter((p) => p === 'app' || $(p).checked);
    const all = parts.reduce((sum, p) => sum + size[p], 0);
    const reached = parts.indexOf(step);
    let [below, sum] = [0, 0];
    const layers = parts.map((part, i) => {
      if (i < reached) below += size[part];
      sum += size[part];
      return { part, to: sum / all };
    });
    const share = Math.min(1, (below + came) / all);
    // A little is there from the start, and the brim is kept for the end.
    window.liquid.pour(.05 + share * .9, layers.map((l) => ({ ...l, to: .05 + l.to * .9 })));
    $('progress').value = share * 100;
  }

  function inInk(title, line) {
    $('ink').querySelector('h1').textContent = title;
    $('ink').querySelector('p').textContent = line;
  }

  function words(doing, far) {
    if ($('doing').textContent !== doing) $('doing').textContent = doing;
    $('far').textContent = far;
    inInk(doing, far);
  }

  /* How fast it comes, and so how long it still takes. Of the last few seconds, so that it follows the line. */
  let seen = [];
  function speed(got) {
    const at = performance.now();
    if (seen.length && got < seen[seen.length - 1].got) seen = [];
    if (!seen.length || at - seen[seen.length - 1].at > 200) seen.push({ at, got });
    seen = seen.filter((s) => at - s.at < 8000);
    const [first, last] = [seen[0], seen[seen.length - 1]];
    return last.at - first.at > 400 ? (last.got - first.got) / ((last.at - first.at) / 1000) : 0;
  }

  function left(seconds) {
    if (seconds < 50) return 'less than a minute left';
    const minutes = Math.round(seconds / 60) || 1;
    if (minutes > 90) return `about ${Math.round(minutes / 60)} hours left`;
    return `about ${minutes} minute${minutes === 1 ? '' : 's'} left`;
  }

  /* The button in the taskbar fills too, for whoever does something else meanwhile. */
  const taskbar = (status, progress) => me.setProgressBar?.({ status, progress }).catch(() => {});

  let latest = null;
  let heard = 0;
  let began = 0;
  function tell(p) {
    heard = performance.now();
    if (latest?.step !== p.step) { seen = []; began = heard; }
    latest = p;
    // Files being put in place can't be stopped half way.
    $('cancel').hidden = p.step === 'install';
    // Primnox is there already: what is left can also be fetched by the app.
    $('cancel').textContent = p.step === 'download' ? 'Cancel' : 'Skip the rest';
    if (p.step === 'install') {
      pour('app', size.app);
      window.liquid.stream(0);
      taskbar('indeterminate');
      words(STEP.install, 'This takes a minute or two.');
      return;
    }
    const part = p.step === 'download' ? 'app' : p.step;
    if (p.total) size[part] = p.total;
    pour(part, p.came);
    const rate = speed(p.came);
    // A thread at 1 MB a second, full at 30: a line's speeds differ by hundreds, so by how many times faster.
    window.liquid.stream(p.came ? Math.min(1, Math.max(.3, .3 + Math.log10(Math.max(1, rate / 1e6)) * .47)) : 0);
    taskbar('normal', Math.round($('progress').value));
    if (!p.total) {
      words(STEP[p.step], p.came ? `${mb(p.came)} MB` : 'Looking for the newest version…');
      return;
    }
    const far = `${mb(p.came)} of ${mb(p.total)} MB`;
    // Not from the first second: a guess that jumps about is worse than none.
    words(STEP[p.step], rate && heard - began > 3000 ? `${far}, ${left((p.total - p.came) / rate)}` : far);
  }

  /* A line that has gone quiet is said, and the stream thins away. */
  setInterval(() => {
    if (!going || !latest || latest.step === 'install' || performance.now() - heard < 4000) return;
    window.liquid.stream(0);
    seen = [];
    if (latest.came) words(STEP[latest.step], `${mb(latest.came)} MB so far. Waiting for the connection…`);
  }, 1000);

  async function install() {
    going = true;
    latest = null;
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
      const later = {
        '': '',
        mirror: ' The Privacy Mirror still has to download. Primnox does that by itself.',
        memory: ' Memory search still has to download. Primnox does that by itself.',
      }[done.missed.length > 1 ? 'both' : done.missed.join()] ?? ' The Privacy Mirror and memory search still have to download. Primnox does that by itself.';
      $('done-says').textContent = `Version ${done.version} is installed.${later}`;
      window.liquid.done();
      taskbar('none');
      show('done');
    } catch (why) {
      $('why').textContent = typeof why === 'string' ? why : 'Something went wrong. Try again.';
      window.liquid.drain();
      taskbar('none');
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
    const said = await open({ directory: true, title: 'Choose a folder for Primnox' });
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
    size.mirror = s.mirrorBytes || 370e6;
    size.memory = s.memoryBytes;
    $('mirror-size').textContent = `${mb(s.mirrorBytes) || 'about 370'} MB`;
    $('memory-size').textContent = `${mb(s.memoryBytes)} MB`;
    return useFolder(s.folder);
  });
})();
