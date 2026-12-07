/* One theme toggle. Keep the existing claro/oscuro values and browser key. */
(function () {
    var CLAVE = 'sgr-tema';
    function actual() { return document.documentElement.getAttribute('data-theme') || 'claro'; }
    function marcar() {
        var t = actual();
        document.querySelectorAll('[data-tema-toggle]').forEach(function (b) {
            b.setAttribute('aria-pressed', t === 'oscuro' ? 'true' : 'false');
            b.setAttribute('title', 'Tema ' + t + '. Cambiar a ' + (t === 'claro' ? 'oscuro' : 'claro'));
        });
    }
    function aplicar(t) {
        document.documentElement.setAttribute('data-theme', t);
        try { localStorage.setItem(CLAVE, t); } catch (e) { /* Current page still works without storage. */ }
        marcar();
    }
    document.addEventListener('click', function (e) {
        var b = e.target.closest('[data-tema-toggle]');
        if (b) { aplicar(actual() === 'claro' ? 'oscuro' : 'claro'); }
    });
    document.addEventListener('DOMContentLoaded', marcar);
    marcar();
})();
