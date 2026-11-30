/* Patch small read-only status panels without restarting images or focus. */
(() => {
  function patchChildren(parent, incoming) {
    for (let i = 0; i < incoming.childNodes.length; i++) {
      const next = incoming.childNodes[i], old = parent.childNodes[i];
      if (!old) { parent.append(next.cloneNode(true)); continue; }
      if (old.nodeType !== next.nodeType || old.nodeName !== next.nodeName) {
        old.replaceWith(next.cloneNode(true)); continue;
      }
      if (old.nodeType !== Node.ELEMENT_NODE) {
        if (old.nodeValue !== next.nodeValue) old.nodeValue = next.nodeValue;
        continue;
      }
      for (const attr of [...old.attributes]) if (!next.hasAttribute(attr.name)) old.removeAttribute(attr.name);
      for (const attr of next.attributes) if (old.getAttribute(attr.name) !== attr.value) old.setAttribute(attr.name, attr.value);
      patchChildren(old, next);
    }
    while (parent.childNodes.length > incoming.childNodes.length) parent.lastChild.remove();
  }
  window.creatoropsPatch = (host, html) => {
    const template = document.createElement('template'); template.innerHTML = html;
    patchChildren(host, template.content);
  };
})();
