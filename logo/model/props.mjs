// Foreground details are drawn at the desk plane, independent of head motion.
const book = `<path fill="#91b8fa" d="M86 171q22-2 44 7 20-9 44-7v37q-24-1-44 6-22-7-44-6Z"/>
  <path fill="#fffaf1" d="M91 165q22-1 39 8 18-9 39-8v33q-20 0-39 9-18-9-39-9Z"/>
  <path d="M130 173v34"/>`;
const laptop = `<path fill="#a7c6fb" d="M94 165h82q6 0 4 6l-8 35H96l-7-35q-1-6 5-6Z"/>
  <circle cx="135" cy="185" r="5" fill="#fff9ee" stroke="none"/>
  <rect x="75" y="204" width="103" height="8" rx="4" fill="#fff9ee"/>`;
const note = `<path d="M0 0v-24l19-5v24" fill="none"/>
  <path d="M0-18l19-5"/>
  <ellipse rx="6" ry="4" cx="-5" cy="0" fill="#87adf7"/>
  <ellipse rx="6" ry="4" cx="14" cy="-5" fill="#87adf7"/>`;
const art = {
  'seat-phone':`<g transform="rotate(14 171 171)"><rect x="152" y="141" rx="7" width="37" height="62" fill="#90b6fe"/>
    <circle cx="162" cy="151" r="3" fill="#fff8ed"/><path d="M166 195h9"/></g>`,
  'seat-book':book, library:book,
  'seat-music':`<g transform="translate(188 66) rotate(12)">${note}</g>`,
  'seat-sleep':`<path fill="none" d="M164 72h13l-13 13h13m6-38h18l-18 18h18"/>`,
  'seat-coffee':`<path fill="none" d="M176 176q24-5 18 10-3 8-20 8"/>
    <path fill="#f7bd82" d="M131 170h49q0 37-16 37h-17q-16 0-16-37Z"/>
    <ellipse cx="155.5" cy="170" rx="24.5" ry="5" fill="#835844"/><path d="M126 208h60"/>`,
  'seat-writing':`<path fill="#fff" d="M78 208l14-17h68l-5 17Z"/>
    <path fill="#f7bf74" d="M127 199l4-12 42-39q5-2 9 8l-43 39Z"/>`,
  'seat-type':laptop, 'seat-reply':laptop, 'desk-working':laptop
};
export function prop(name) {
  return art[name] ? `<g fill="none" stroke="#40383a" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">${art[name]}</g>` : '';
}
