const mongoose = require('mongoose');

const taskSchema = new mongoose.Schema(
  {
    title: { type: String, required: true, trim: true, maxlength: 200 },
    priority: { type: String, enum: ['niski', 'średni', 'wysoki'], default: 'średni' },
    done: { type: Boolean, default: false }
  },
  { timestamps: true }
);

module.exports = mongoose.model('Task', taskSchema);
