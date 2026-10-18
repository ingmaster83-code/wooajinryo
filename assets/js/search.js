/* 홈 검색: /assets/search.json = ["i",항목명,slug,병원수] | ["h",병원명,slug,종별,지역] */
(function () {
  var q = document.getElementById('q'), box = document.getElementById('sr');
  if (!q || !box) return;
  var data = null, loading = false;
  function load(cb) {
    if (data) return cb();
    if (loading) return;
    loading = true;
    fetch('/assets/search.json').then(function (r) { return r.json(); }).then(function (j) { data = j; cb(); }).catch(function () { loading = false; });
  }
  function norm(s) { return s.replace(/\s/g, '').toLowerCase(); }
  function render() {
    var t = norm(q.value);
    if (!t || !data) { box.style.display = 'none'; return; }
    var a = [], b = [];
    for (var i = 0; i < data.length && a.length < 20; i++) {
      var p = norm(data[i][1]).indexOf(t);
      if (p === 0) a.push(data[i]); else if (p > 0 && b.length < 20) b.push(data[i]);
    }
    var res = a.concat(b).slice(0, 12);
    if (!res.length) { box.innerHTML = '<a href="#" onclick="return false">검색 결과가 없습니다 (병원급 의료기관만 수록)</a>'; box.style.display = 'block'; return; }
    box.innerHTML = res.map(function (r) {
      if (r[0] === 'i') return '<a href="/item/' + encodeURI(r[2]) + '/">' + r[1] + '<small>항목 · 병원 ' + r[3].toLocaleString('ko-KR') + '곳</small></a>';
      return '<a href="/hospital/' + encodeURI(r[2]) + '/">' + r[1] + '<small>' + r[3] + ' · ' + r[4] + '</small></a>';
    }).join('');
    box.style.display = 'block';
  }
  q.addEventListener('focus', function () { load(render); });
  q.addEventListener('input', function () { load(render); });
  document.addEventListener('click', function (e) { if (!box.contains(e.target) && e.target !== q) box.style.display = 'none'; });
})();
