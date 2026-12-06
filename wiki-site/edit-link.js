// mdBook builds edit links as .../wiki/src/Page.md/_edit but the wiki wants .../wiki/Page/_edit
document.querySelectorAll('a[href$=".md/_edit"]').forEach((a) => {
  a.href = a.href.replace(/\/wiki\/(?:src\/)?(.+)\.md\/_edit$/, "/wiki/$1/_edit");
});
