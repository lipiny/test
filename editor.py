# coding: utf-8
# Left-right comparison editor (fully English UI)
# Usage: python server.py -> open http://127.0.0.1:5000
# Note: Direct overwrite saving requires a Chromium-based browser (Chrome/Edge)

import sys

try:
    from flask import Flask, Response
    print("[OK] Flask loaded successfully", flush=True)
except ImportError as e:
    print("[ERROR] Flask is not installed:", e, flush=True)
    print("Fix: pip install flask", flush=True)
    input("Press Enter to exit...")
    sys.exit(1)

app = Flask(__name__)

PAGE = """\
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        table {
            table-layout: fixed;
            width: 100%;
            border-collapse: separate;
            border-spacing: 0;
            font-family: monospace;
            font-size: 14px;
        }
        td {
            white-space: pre-wrap;
            word-break: break-all;
            vertical-align: top;
            outline: none;
        }
        td.cell {
            width: 40%;
            padding: 2px 4px;
            border: 1px solid #ccc;
            background: #fff;
        }
        td.num {
            width: 3%;
            border: none;
            color: #999;
            font-size: 12px;
            text-align: right;
            padding: 2px 4px 0 0;
        }
        td.sel {
            width: 6%;
            border: none;
            padding: 0 2px;
            white-space: nowrap;
        }
        td.sel select {
            font-size: 11px;
            width: 100%;
            padding: 0;
            background: #f8f8f8;
            border: 1px solid #bbb;
        }
        td.btn {
            width: 6%;
            border: none;
            text-align: center;
            white-space: nowrap;
            padding: 0;
        }
        td.btn button {
            font-size: 11px;
            padding: 0 3px;
            margin: 0;
            cursor: pointer;
            background: none;
            border: 1px solid #bbb;
        }
        td.btn button:hover {
            background: #eee;
        }
        td.cell:focus {
            background: #fffbe6;
        }
        td.cell p, td.cell div {
            margin: 0;
        }
        .bar {
            margin-bottom: 6px;
        }
        .bar button {
            padding: 4px 12px;
            margin-right: 8px;
        }
        #meta {
            width: 50%;
            margin-bottom: 8px;
            border-collapse: collapse;
            font-family: monospace;
            font-size: 14px;
        }
        #meta td {
            border: 1px solid #ccc;
            padding: 2px 6px;
        }
        #meta td.label {
            width: 30%;
            background: #f8f8f8;
            white-space: nowrap;
        }
        #meta input {
            width: 100%;
            border: none;
            outline: none;
            font-family: monospace;
            font-size: 14px;
            background: transparent;
            padding: 0;
        }
        #meta input:focus {
            background: #fffbe6;
        }
        #meta select {
            width: 100%;
            border: none;
            outline: none;
            font-family: monospace;
            font-size: 14px;
            background: #fff;
            padding: 0;
        }
        #toast {
            position: fixed;
            top: 10px;
            right: 10px;
            background: #333;
            color: #fff;
            padding: 8px 16px;
            border-radius: 4px;
            font-size: 13px;
            opacity: 0;
            transition: opacity 0.3s;
            pointer-events: none;
            z-index: 999;
        }
        #toast.show {
            opacity: 0.9;
        }
    </style>
</head>
<body>
    <div class="bar">
        <button type="button" onclick="load()">Load</button>
        <button type="button" onclick="save()">Save</button>
        <button type="button" onclick="exportData()">Export</button>
    </div>

    <table id="meta">
        <tr>
            <td class="label">language:</td>
            <td><select id="meta_language1"></select></td>
        </tr>
        <tr>
            <td class="label">language:</td>
            <td><select id="meta_language2"></select></td>
        </tr>
        <tr>
            <td class="label">publisher:</td>
            <td><input id="meta_publisher"></td>
        </tr>
        <tr>
            <td class="label">date:</td>
            <td><input id="meta_date"></td>
        </tr>
    </table>

    <div id="toast"></div>
    <table id="t"></table>

    <script>
        // Language code mapping (keys are used for the meta dropdowns)
        const LANG = { "English": "en", "Chinese": "zh", "Japanese": "ja" };
        let L = [], R = [];
        let Sel = [];
        let LHandle = null, RHandle = null;
        let toastTimer = null;

        function toast(msg, ms = 1500) {
            const t = document.getElementById("toast");
            t.textContent = msg;
            t.classList.add("show");
            clearTimeout(toastTimer);
            toastTimer = setTimeout(() => t.classList.remove("show"), ms);
        }

        // Fill the two meta language dropdowns from LANG keys (no blank option: required)
        function initMetaLang() {
            for (const id of ["meta_language1", "meta_language2"]) {
                const s = document.getElementById(id);
                s.innerHTML = "";
                for (const key of Object.keys(LANG)) {
                    const o = document.createElement("option");
                    o.value = key;
                    o.textContent = key;
                    s.appendChild(o);
                }
            }
        }

        // Load: pick two files (first = left, second = right)
        async function load() {
            let fileHandles;
            try {
                fileHandles = await window.showOpenFilePicker({ multiple: true });
            } catch (e) {
                return; // user cancelled
            }
            if(fileHandles.length !== 2){
                toast("Please select exactly 2 files!",2500);
                return;
            }
            [LHandle, RHandle] = fileHandles;
            const lf = await LHandle.getFile();
            const rf = await RHandle.getFile();
            const tl = await lf.text();
            const tr = await rf.text();
            L = tl.replace(/\\r\\n/g, "\\n").split("\\n");
            R = tr.replace(/\\r\\n/g, "\\n").split("\\n");
            Sel = [];
            render();
        }

        // Collect current cell contents into L / R / Sel
        // Cell layout: [0]=number [1]=dropdown [2]=left buttons [3]=left text [4]=right text [5]=right buttons
        function sync() {
            const trs = document.querySelectorAll("#t tr");
            L = []; R = []; Sel = [];
            trs.forEach(tr => {
                L.push(tr.cells[3].innerText.replace(/\\u200b/g, ""));
                R.push(tr.cells[4].innerText.replace(/\\u200b/g, ""));
                const selEl = tr.cells[1].querySelector("select");
                Sel.push(selEl ? selEl.value : "");
            });
        }

        function render() {
            const t = document.getElementById("t");
            t.innerHTML = "";
            const n = Math.max(L.length, R.length, 1);
            for (let i = 0; i < n; i++) {
                const tr = document.createElement("tr");
                tr.appendChild(numCell(i));
                tr.appendChild(selCell(i));
                tr.appendChild(btnCell("L", i));
                tr.appendChild(dataCell(L[i]));
                tr.appendChild(dataCell(R[i]));
                tr.appendChild(btnCell("R", i));
                t.appendChild(tr);
            }
        }

        function numCell(i) {
            const td = document.createElement("td");
            td.className = "num";
            td.innerText = (i + 1);
            return td;
        }

        function selCell(i) {
            const td = document.createElement("td");
            td.className = "sel";
            const s = document.createElement("select");
            for (const v of ["", "##", "h3", "letter"]) {
                const o = document.createElement("option");
                o.value = v;
                o.textContent = v;
                s.appendChild(o);
            }
            s.value = (Sel[i] !== undefined ? Sel[i] : "");
            td.appendChild(s);
            return td;
        }

        function dataCell(txt) {
            const td = document.createElement("td");
            td.className = "cell";
            td.contentEditable = "plaintext-only";
            td.innerText = txt || "\u200b";
            return td;
        }

        function btnCell(side, i) {
            const td = document.createElement("td");
            td.className = "btn";
            const add = document.createElement("button");
            add.textContent = "+";
            add.title = "Insert empty row below";
            add.onclick = () => op(side, "add", i);

            const del = document.createElement("button");
            del.textContent = "-";
            del.title = "Delete this row";
            del.onclick = () => op(side, "del", i);

            const merge = document.createElement("button");
            merge.textContent = "U";
            merge.title = "Merge with next line";
            merge.onclick = () => op(side, "merge", i);

            td.appendChild(add);
            td.appendChild(del);
            td.appendChild(merge);
            return td;
        }

        function op(side, action, i) {
            sync();
            const arr = (side === "L") ? L : R;
            if (action === "add") {
                arr.splice(i + 1, 0, "");
                Sel.splice(i + 1, 0, "");
            } else if (action === "merge") {
                if (i + 1 >= arr.length) return;
                arr[i] = arr[i] + arr[i + 1];
                arr.splice(i + 1, 1);
                Sel.splice(i + 1, 1);
            } else { // del
                if (arr.length <= 1) return;
                if (i >= arr.length) return;
                arr.splice(i, 1);
                Sel.splice(i, 1);
            }
            render();
        }

        // Save: overwrite the originally opened files directly
        async function save() {
            sync();
            if (!LHandle || !RHandle) {
                toast("Please load files first");
                return;
            }
            const jobs = [[LHandle, L], [RHandle, R]];
            let partialSuccess = false;
            try {
                const writables = [];
                for(const [h,] of jobs){
                    writables.push(await h.createWritable());
                }
                for(let idx=0; idx<jobs.length; idx++){
                    const w = writables[idx];
                    const arr = jobs[idx][1];
                    await w.write(arr.join("\\n"));
                    await w.close();
                    partialSuccess = true;
                }
                toast("Saved");
            } catch (e) {
                if(partialSuccess){
                    toast("Part of files saved! Error:" + e.message,4000);
                }else{
                    toast("Save failed: " + e.message, 3000);
                }
            }
        }

        // Export: meta first, then process rows by their dropdown rules
        function exportData() {
            sync();
            const lang1El = document.getElementById("meta_language1");
            const lang2El = document.getElementById("meta_language2");
            const lang1 = lang1El ? lang1El.value : "";
            const lang2 = lang2El ? lang2El.value : "";
            if (!lang1 || !lang2) {
                toast("Please select both languages", 3000);
                return;
            }
            const publisher = document.getElementById("meta_publisher").value;
            const date = document.getElementById("meta_date").value;
            const out = [];

            // --- meta section ---
            out.push("language: " + lang1);
            out.push("language: " + lang2);
            out.push("publisher: " + publisher);
            out.push("date: " + date);
            out.push("");

            // --- body: interleaved, per-row dropdown rules ---
            const code1 = LANG[lang1] !== undefined ? LANG[lang1] : lang1;
            const code2 = LANG[lang2] !== undefined ? LANG[lang2] : lang2;
            const n = Math.max(L.length, R.length);
            for (let i = 0; i < n; i++) {
                const l = L[i] !== undefined ? L[i] : "";
                const r = R[i] !== undefined ? R[i] : "";
                const sel = Sel[i] !== undefined ? Sel[i] : "";
                switch (sel) {
                    case "##":
                        out.push("");
                        out.push("## " + l + " | " + r);
                        out.push("");
                        break;
                    case "h3":
                        out.push("h3: " + l + " | " + r);
                        break;
                    case "letter":
                        out.push(code1 + ": " + l);
                        out.push(code2 + ": " + r);
                        break;
                    default:
                        out.push(code1 + ": " + l);
                        out.push(code2 + ": " + r);
                }
            }

            const a = document.createElement("a");
            a.href = URL.createObjectURL(new Blob([out.join("\\n")], { type: "text/plain" }));
            a.download = "export.txt";
            a.click();
            URL.revokeObjectURL(a.href);
            toast("Exported export.txt");
        }

        initMetaLang();
        render();
    </script>
</body>
</html>
"""

@app.route("/")
def index():
    return Response(PAGE, mimetype="text/html")

if __name__ == "__main__":
    print("[OK] Server started. Open http://127.0.0.1:5000 in your browser", flush=True)
    try:
        app.run(debug=False, use_reloader=False, threaded=True)
        #app.run(host="127.0.0.1", debug=False, use_reloader=False, threaded=True)
    except Exception:
        import traceback
        traceback.print_exc()
    finally:
        input("Press Enter to exit...")
