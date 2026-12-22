const installationPhotos = (() => {
    const get = id => document.getElementById(id);
    const picker = get('photoFiles'), add = get('photoAdd'), status = get('photoStatus');
    const dialog = get('photoDialog'), tools = get('photoTools');
    const image = dialog.querySelector('img'), canvas = dialog.querySelector('canvas');
    const zoom = tools.querySelector('input'), link = dialog.querySelector('a');
    let photos = [], busy = false, generation = 0, editing, turns, x, y, drag;
    const source = p => p.id ? 'api.php?action=photo&id=' + p.id : p.image;
    const stored = id => ({ id, thumb: 'api.php?action=photo&thumb=1&id=' + id });

    function download(a, p, i) {
        a.href = source(p) + (p.id ? '&download=1' : '');
        a.download = p.id ? '' : 'installation-' + (i + 1) + (p.image.startsWith('data:image/png') ? '.png' : '.jpg');
        a.textContent = '다운로드';
    }

    function encode(input, mime, size, limit) {
        const c = document.createElement('canvas');
        let scale = Math.min(1, size / Math.max(input.width, input.height));
        for (;;) {
            c.width = Math.max(1, Math.round(input.width * scale));
            c.height = Math.max(1, Math.round(input.height * scale));
            const ctx = c.getContext('2d');
            if (mime === 'image/jpeg') {
                ctx.fillStyle = 'white';
                ctx.fillRect(0, 0, c.width, c.height);
            }
            ctx.drawImage(input, 0, 0, c.width, c.height);
            const data = c.toDataURL(mime, .88);
            if (data === 'data:,') throw Error('사진을 처리하지 못했습니다.');
            if (data.length <= limit) return data;
            scale *= .85;
        }
    }

    function convert(input, mime) {
        return { image: encode(input, mime, 2560, 680000), thumb: encode(input, 'image/jpeg', 180, 40000) };
    }

    function draw() {
        const w = image.naturalWidth, h = image.naturalHeight, z = Number(zoom.value);
        canvas.width = Math.max(1, Math.round((turns % 2 ? h : w) / z));
        canvas.height = Math.max(1, Math.round((turns % 2 ? w : h) / z));
        const ctx = canvas.getContext('2d');
        ctx.translate(canvas.width / 2, canvas.height / 2);
        ctx.rotate(turns * Math.PI / 2);
        ctx.drawImage(image, -w / 2 + x * w * (1 - 1/z), -h / 2 + y * h * (1 - 1/z));
    }

    zoom.oninput = draw;
    get('photoRotate').onclick = () => { turns = (turns + 1) % 4; draw(); };
    canvas.onpointerdown = e => {
        canvas.setPointerCapture(e.pointerId);
        drag = [e.clientX, e.clientY, x, y];
    };
    canvas.onlostpointercapture = () => { drag = null; };
    canvas.onpointermove = e => {
        if (!drag || zoom.value <= 1) return;
        const dx = (e.clientX - drag[0]) / canvas.clientWidth / (zoom.value - 1);
        const dy = (e.clientY - drag[1]) / canvas.clientHeight / (zoom.value - 1);
        const clamp = v => Math.max(-.5, Math.min(.5, v));
        x = clamp(drag[2] + [dx, dy, -dx, -dy][turns]);
        y = clamp(drag[3] + [dy, -dx, -dy, dx][turns]);
        draw();
    };
    get('photoApply').onclick = () => {
        const i = photos.indexOf(editing);
        if (i >= 0) photos[i] = convert(canvas, editing.image.startsWith('data:image/png') ? 'image/png' : 'image/jpeg');
        dialog.close();
        refresh();
    };
    get('photoClose').onclick = () => dialog.close();
    dialog.onclose = () => {
        image.removeAttribute('src');
        link.removeAttribute('href');
        canvas.width = 0;
        editing = null;
    };

    async function open(p, i, edit) {
        if (dialog.open) return;
        editing = edit ? p : null;
        download(link, p, i);
        link.hidden = image.hidden = edit;
        tools.hidden = canvas.hidden = true;
        image.src = source(p);
        dialog.showModal();
        try {
            await image.decode();
            if (!edit || editing !== p) return;
            turns = x = y = 0;
            zoom.value = 1;
            draw();
            tools.hidden = canvas.hidden = false;
        } catch {
            if (dialog.open) {
                dialog.close();
                window.alert('사진을 불러오지 못했습니다. 다시 로그인하거나 새로고침해 주세요.');
            }
        }
    }

    function render(list, items, editable) {
        list.replaceChildren();
        items.forEach((p, i) => {
            const card = document.createElement('div');
            const button = (label, fn) => {
                const b = document.createElement('button');
                b.type = 'button';
                b.textContent = label;
                b.onclick = fn;
                card.append(b);
                return b;
            };
            let last = 0;
            const view = button('', e => {
                const now = Date.now();
                if (!e.detail || now - last < 400) open(p, i, false);
                last = now;
            });
            const img = new Image();
            img.alt = '설치 사진 ' + (i + 1) + ' 확대';
            img.loading = 'lazy';
            img.src = p.thumb;
            view.append(img);
            view.ondblclick = () => open(p, i, false);
            if (editable) {
                button('편집', () => { if (!isSubmittingRecord) open(p, i, true); });
                button('삭제', () => {
                    if (isSubmittingRecord) return;
                    photos.splice(i, 1);
                    refresh();
                });
            }
            const a = document.createElement('a');
            download(a, p, i);
            card.append(a);
            list.append(card);
        });
    }

    function refresh() {
        get('photoCount').textContent = photos.length + ' / 10';
        add.disabled = busy || photos.length >= 10;
        render(get('photoList'), photos, true);
    }

    add.onclick = () => { if (!isSubmittingRecord) picker.click(); };
    picker.onchange = async () => {
        const files = Array.from(picker.files);
        picker.value = '';
        if (isSubmittingRecord) return;
        if (photos.length + files.length > 10) {
            status.textContent = '최대 10장까지 등록할 수 있습니다. ' + (10 - photos.length) + '장 이하로 다시 선택해 주세요.';
            return;
        }
        const token = generation;
        busy = add.disabled = true;
        status.textContent = '사진을 처리하고 있습니다.';
        let failed = 0;
        for (const file of files) {
            let bitmap;
            try {
                const bytes = new Uint8Array(await file.slice(0, 8).arrayBuffer());
                const mime = bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255 ? 'image/jpeg'
                    : bytes.join() === '137,80,78,71,13,10,26,10' ? 'image/png' : '';
                if (!mime || (file.type && file.type !== mime)) throw Error();
                bitmap = await createImageBitmap(file);
                if (generation !== token) return;
                photos.push(convert(bitmap, mime));
            } catch { failed++; }
            finally { bitmap?.close(); }
            if (generation !== token) return;
        }
        busy = false;
        status.textContent = failed ? failed + '장을 등록하지 못했습니다. 정상적인 JPEG·PNG 파일을 선택해 주세요.' : '';
        refresh();
    };

    return {
        get busy() { return busy; },
        reset(ids = []) {
            generation++;
            if (dialog.open) dialog.close();
            busy = false;
            photos = ids.map(stored);
            status.textContent = '';
            refresh();
        },
        show(parent, ids) {
            const list = document.createElement('div');
            list.className = 'photo-list';
            render(list, ids.map(stored), false);
            parent.append(list);
        },
        payload() {
            return photos.map(p => p.id || { image: p.image.split(',')[1], thumb: p.thumb.split(',')[1] });
        }
    };
})();
