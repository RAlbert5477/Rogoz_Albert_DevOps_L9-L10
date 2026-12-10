const list = document.getElementById('tasks');
const form = document.getElementById('new-task');

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options
  });
  if (!res.ok && res.status !== 204) throw new Error((await res.json()).error || res.statusText);
  return res.status === 204 ? null : res.json();
}

function render(tasks) {
  list.innerHTML = '';
  for (const t of tasks) {
    const li = document.createElement('li');
    li.className = t.done ? 'done' : '';

    const box = document.createElement('input');
    box.type = 'checkbox';
    box.checked = t.done;
    box.onchange = () => api(`/api/tasks/${t._id}`, {
      method: 'PATCH',
      body: JSON.stringify({ done: box.checked })
    }).then(load);

    const title = document.createElement('span');
    title.textContent = t.title;

    const prio = document.createElement('small');
    prio.className = `prio prio-${t.priority === 'średni' ? 'sredni' : t.priority}`;
    prio.textContent = t.priority;

    const del = document.createElement('button');
    del.textContent = '✕';
    del.title = 'Usuń';
    del.onclick = () => api(`/api/tasks/${t._id}`, { method: 'DELETE' }).then(load);

    li.append(box, title, prio, del);
    list.append(li);
  }
}

async function load() {
  try {
    const [tasks, stats, health] = await Promise.all([
      api('/api/tasks'),
      api('/api/stats'),
      fetch('/health').then(r => r.json())
    ]);
    render(tasks);
    document.getElementById('stats').textContent =
      `Wszystkie: ${stats.total} · otwarte: ${stats.open} · zrobione: ${stats.done}`;
    document.getElementById('health').textContent =
      `Instancja: ${health.host} · baza: ${health.db}`;
  } catch (e) {
    document.getElementById('stats').textContent = 'Błąd: ' + e.message;
  }
}

form.onsubmit = async (e) => {
  e.preventDefault();
  const title = document.getElementById('title');
  await api('/api/tasks', {
    method: 'POST',
    body: JSON.stringify({ title: title.value, priority: document.getElementById('priority').value })
  });
  title.value = '';
  load();
};

load();
