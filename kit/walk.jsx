// What a person does by hand in Premiere, for walk.py: a project, clips, a selection, the playhead, save, close, open.
// ES3, ASCII. Every function answers with JSON, or "WALK_ERROR:" and what is wrong.
(function (g) {
    function json(v) {
        var out = [], i, k;
        if (v === null || v === undefined || typeof v === "function") { return "null"; }
        if (typeof v === "number") { return isFinite(v) ? String(v) : "null"; }
        if (typeof v === "boolean") { return String(v); }
        if (typeof v !== "object") {
            return '"' + String(v).replace(/[\\"]/g, "\\$&").replace(/[\u0000-\u001f\u007f-\uffff]/g, function (c) { return "\\u" + ("000" + c.charCodeAt(0).toString(16)).slice(-4); }) + '"';
        }
        if (v instanceof Array) { for (i = 0; i < v.length; i += 1) { out.push(json(v[i])); } return "[" + out.join(",") + "]"; }
        for (k in v) { if (v.hasOwnProperty(k)) { out.push(json(k) + ":" + json(v[k])); } }
        return "{" + out.join(",") + "}";
    }
    function sequence() { var s = app.project && app.project.activeSequence; if (!s) { throw new Error("no sequence"); } return s; }
    function find(name) {
        var all = app.project.rootItem.children, i;
        for (i = 0; i < all.numItems; i += 1) { if (all[i].name === name) { return all[i]; } }
        throw new Error("no item " + name);
    }
    function look(all, kind, out) {
        var i, j, c, m;
        for (i = 0; i < all.numTracks; i += 1) {
            for (j = 0; j < all[i].clips.numItems; j += 1) {
                c = all[i].clips[j]; m = "";
                try { m = c.projectItem ? c.projectItem.getMediaPath() : ""; } catch (e) { m = "?" + e.message; }
                out.push({kind: kind, track: i, index: j, name: c.name, start: Number(c.start.seconds), end: Number(c.end.seconds), ticks: String(c.start.ticks), off: Boolean(c.disabled), selected: Boolean(c.isSelected()),
                    media: m, offline: Boolean(c.projectItem && c.projectItem.isOffline())});
            }
        }
    }
    var api = {
        about: function () { return {version: app.version, build: String(app.build), project: app.project ? app.project.path : null, name: app.project ? app.project.name : null}; },
        /* {project, files, name} */
        make: function (a) {
            var i, items = [];
            app.newProject(a.project);
            if (!app.project) { throw new Error("no new project"); }
            app.project.importFiles(a.files, true, app.project.rootItem, false);
            for (i = 0; i < a.files.length; i += 1) { items.push(find(a.files[i].replace(/^.*[\\\/]/, ""))); }
            app.project.createNewSequenceFromClips(a.name, items, app.project.rootItem);
            return {sequence: sequence().name, clips: sequence().videoTracks[0].clips.numItems};
        },
        state: function () {
            var s = sequence(), out = [];
            look(s.videoTracks, "video", out); look(s.audioTracks, "audio", out);
            return {project: app.project.path, name: s.name, playhead: Number(s.getPlayerPosition().seconds), video: s.videoTracks.numTracks, audio: s.audioTracks.numTracks, clips: out};
        },
        /* {start}: the clips that begin there, picture and sound, as one click on them. */
        select: function (a) {
            var s = sequence(), n = 0;
            function of(all) {
                var i, j, on;
                for (i = 0; i < all.numTracks; i += 1) { for (j = 0; j < all[i].clips.numItems; j += 1) {
                    on = String(all[i].clips[j].start.ticks) === a.start;
                    all[i].clips[j].setSelected(on, true); n += on ? 1 : 0;
                } }
            }
            of(s.videoTracks); of(s.audioTracks);
            return {selected: n};
        },
        playhead: function (a) { sequence().setPlayerPosition(String(a.ticks)); return {}; },
        frame: function (a) {
            app.enableQE();
            var t = qe.project.getActiveSequence().CTI.timecode;
            qe.project.getActiveSequence().exportFramePNG(t, a.file);
            return {at: t, there: new File(a.file).exists || new File(a.file + ".png").exists};
        },
        save: function () { app.project.save(); return {project: app.project.path}; },
        close: function () { var p = app.project.path; app.project.closeDocument(0, 0); return {closed: p}; },
        /* Without a question, and not into the list of recent projects. */
        open: function (a) { app.openDocument(a.project, true, true, true, true); return {project: app.project.path, sequence: sequence().name}; },
        quit: function () { app.quit(); return {}; }
    };
    g.BAEWalk = {call: function (name, a) { try { return json(api[name](a || {})); } catch (e) { return "WALK_ERROR:" + String(e.message || e) + (e.line ? " (line " + e.line + ")" : ""); } }};
}($.global));
"walk.jsx";
