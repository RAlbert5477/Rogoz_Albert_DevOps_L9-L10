const path = require('path');
const os = require('os');
const express = require('express');
const mongoose = require('mongoose');
const Task = require('./models/Task');

const PORT = process.env.PORT || 3000;
const MONGO_URL = process.env.MONGO_URL || 'mongodb://localhost:27017/taskboard';

const app = express();
app.use(express.json());
app.use(express.static(path.join(__dirname, '..', 'public')));

// Healthcheck: używany przez Docker (healthcheck) i Zabbix (scenariusz web)
app.get('/health', (req, res) => {
  const dbUp = mongoose.connection.readyState === 1;
  res.status(dbUp ? 200 : 503).json({
    status: dbUp ? 'ok' : 'degraded',
    db: dbUp ? 'up' : 'down',
    uptime: Math.round(process.uptime()),
    host: os.hostname()
  });
});

// Statystyki aplikacji: odczytywane przez Zabbix (element typu HTTP agent)
app.get('/api/stats', async (req, res, next) => {
  try {
    const [total, done] = await Promise.all([
      Task.countDocuments(),
      Task.countDocuments({ done: true })
    ]);
    res.json({ total, done, open: total - done });
  } catch (err) {
    next(err);
  }
});

app.get('/api/tasks', async (req, res, next) => {
  try {
    const filter = {};
    if (req.query.done === 'true') filter.done = true;
    if (req.query.done === 'false') filter.done = false;
    const tasks = await Task.find(filter).sort({ createdAt: -1 }).lean();
    res.json(tasks);
  } catch (err) {
    next(err);
  }
});

app.post('/api/tasks', async (req, res, next) => {
  try {
    const { title, priority } = req.body || {};
    if (!title || !String(title).trim()) {
      return res.status(400).json({ error: 'Pole "title" jest wymagane' });
    }
    const task = await Task.create({ title, priority });
    res.status(201).json(task);
  } catch (err) {
    if (err.name === 'ValidationError') return res.status(400).json({ error: err.message });
    next(err);
  }
});

app.patch('/api/tasks/:id', async (req, res, next) => {
  try {
    const update = {};
    for (const key of ['title', 'priority', 'done']) {
      if (req.body && key in req.body) update[key] = req.body[key];
    }
    const task = await Task.findByIdAndUpdate(req.params.id, update, {
      new: true,
      runValidators: true
    });
    if (!task) return res.status(404).json({ error: 'Nie znaleziono zadania' });
    res.json(task);
  } catch (err) {
    if (err.name === 'CastError') return res.status(404).json({ error: 'Nie znaleziono zadania' });
    if (err.name === 'ValidationError') return res.status(400).json({ error: err.message });
    next(err);
  }
});

app.delete('/api/tasks/:id', async (req, res, next) => {
  try {
    const task = await Task.findByIdAndDelete(req.params.id);
    if (!task) return res.status(404).json({ error: 'Nie znaleziono zadania' });
    res.status(204).end();
  } catch (err) {
    if (err.name === 'CastError') return res.status(404).json({ error: 'Nie znaleziono zadania' });
    next(err);
  }
});

app.use((err, req, res, next) => {
  console.error(err);
  res.status(500).json({ error: 'Błąd serwera' });
});

async function connectWithRetry() {
  try {
    await mongoose.connect(MONGO_URL, { serverSelectionTimeoutMS: 5000 });
    console.log('Połączono z MongoDB:', MONGO_URL);
  } catch (err) {
    console.error('Brak połączenia z MongoDB, ponowna próba za 5 s:', err.message);
    setTimeout(connectWithRetry, 5000);
  }
}

// Serwer HTTP startuje od razu, więc /health zwraca 503, dopóki baza nie jest dostępna
app.listen(PORT, () => console.log(`TaskBoard działa na porcie ${PORT}`));
connectWithRetry();
