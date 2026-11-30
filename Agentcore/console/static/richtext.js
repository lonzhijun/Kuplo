/* Small safe renderer: content is escaped before the supported Markdown syntax. */
(() => {
  const escape = text => String(text ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const inline = text => {
    const codes=[];
    let value=escape(text).replace(/`([^`]+)`/g,(_,code)=>{codes.push(`<code>${code}</code>`);return `\u0001${codes.length-1}\u0001`;});
    value=value.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,(_,label,url)=>`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`)
      .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>');
    return value.replace(/\u0001(\d+)\u0001/g,(_,i)=>codes[i]);
  };
  window.creatoropsRichText = text => {
    const lines=String(text??'').split('\n'),out=[];
    let paragraph=[], list=null, code=null;
    const flush=()=>{if(paragraph.length){out.push(`<p>${paragraph.map(inline).join('<br>')}</p>`);paragraph=[];}if(list){out.push(`</${list}>`);list=null;}};
    for(let i=0;i<lines.length;i++){
      const line=lines[i];
      if(line.startsWith('```')){flush();if(code){out.push(`<pre><code>${escape(code.join('\n'))}</code></pre>`);code=null;}else code=[];continue;}
      if(code){code.push(line);continue;}
      if(!line.trim()){flush();continue;}
      const heading=line.match(/^#{1,6}\s+(.+)$/);
      if(heading){flush();out.push(`<h3>${inline(heading[1])}</h3>`);continue;}
      if(line.includes('|') && /^\s*\|?\s*:?-{3}/.test(lines[i+1]||'')){
        flush();const cells=s=>s.trim().replace(/^\||\|$/g,'').split('|').map(c=>c.trim());
        out.push('<div class="rich-table"><table><thead><tr>'+cells(line).map(c=>`<th>${inline(c)}</th>`).join('')+'</tr></thead><tbody>');i++;
        while(lines[i+1]?.includes('|'))out.push('<tr>'+cells(lines[++i]).map(c=>`<td>${inline(c)}</td>`).join('')+'</tr>');
        out.push('</tbody></table></div>');continue;
      }
      const bullet=line.match(/^\s*(?:[-*]|\d+\.)\s+(.+)$/);
      if(bullet){const type=/^\s*\d/.test(line)?'ol':'ul';if(list!==type){flush();out.push(`<${type}>`);list=type;}out.push(`<li>${inline(bullet[1])}</li>`);continue;}
      if(list)flush();
      if(line.startsWith('> ')){flush();out.push(`<blockquote>${inline(line.slice(2))}</blockquote>`);}else paragraph.push(line);
    }
    flush();if(code)out.push(`<pre><code>${escape(code.join('\n'))}</code></pre>`);
    return out.join('');
  };
})();
