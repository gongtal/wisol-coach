document.addEventListener('DOMContentLoaded', function() {
    const uploadArea = document.getElementById('uploadArea');
    const fileInput = document.getElementById('fileInput');
    const fileList = document.getElementById('fileList');
    const postForm = document.getElementById('postForm');
    const submitBtn = document.getElementById('submitBtn');
    const uploadProgress = document.getElementById('uploadProgress');
    const progressBar = document.getElementById('progressBar');
    const progressText = document.getElementById('progressText');
    const uploadedFields = document.getElementById('uploadedFields');

    let selectedFiles = [];

    function formatSize(bytes) {
        if (bytes < 1024) return bytes + 'B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + 'KB';
        if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + 'MB';
        return (bytes / (1024 * 1024 * 1024)).toFixed(1) + 'GB';
    }

    function getFileIcon(name) {
        const ext = name.split('.').pop().toLowerCase();
        const audio = ['mp3','wav','m4a','ogg','aac','wma'];
        const image = ['jpg','jpeg','png','gif','webp'];
        if (audio.includes(ext)) return '<i class="bi bi-mic-fill text-danger me-2"></i>';
        if (image.includes(ext)) return '<i class="bi bi-image-fill text-info me-2"></i>';
        return '<i class="bi bi-file-earmark-fill text-success me-2"></i>';
    }

    function renderFileList() {
        fileList.innerHTML = '';
        if (selectedFiles.length === 0) {
            uploadArea.style.display = 'block';
            return;
        }
        uploadArea.style.display = 'none';

        selectedFiles.forEach((file, idx) => {
            const div = document.createElement('div');
            div.className = 'd-flex align-items-center p-2 bg-light rounded mb-1';
            div.innerHTML = `
                ${getFileIcon(file.name)}
                <span class="flex-grow-1 text-truncate">${file.name}</span>
                <span class="text-muted small me-2">${formatSize(file.size)}</span>
                <button type="button" class="btn btn-sm btn-outline-danger remove-file" data-idx="${idx}">
                    <i class="bi bi-x"></i>
                </button>
            `;
            fileList.appendChild(div);
        });

        // 파일 추가 버튼
        const addBtn = document.createElement('div');
        addBtn.className = 'text-center mt-2';
        addBtn.innerHTML = `<button type="button" class="btn btn-sm btn-outline-secondary" id="addMoreBtn">
            <i class="bi bi-plus-circle me-1"></i>파일 추가
        </button>`;
        fileList.appendChild(addBtn);

        // 이벤트 바인딩
        fileList.querySelectorAll('.remove-file').forEach(btn => {
            btn.addEventListener('click', function() {
                selectedFiles.splice(parseInt(this.dataset.idx), 1);
                renderFileList();
                updateFileInput();
            });
        });
        document.getElementById('addMoreBtn').addEventListener('click', () => fileInput.click());
    }

    function updateFileInput() {
        // DataTransfer를 사용해 fileInput.files를 갱신
        const dt = new DataTransfer();
        selectedFiles.forEach(f => dt.items.add(f));
        fileInput.files = dt.files;
    }

    function addFiles(newFiles) {
        for (const f of newFiles) {
            // 중복 방지 (이름+크기 기준)
            const dup = selectedFiles.some(sf => sf.name === f.name && sf.size === f.size);
            if (!dup) selectedFiles.push(f);
        }
        renderFileList();
        updateFileInput();
    }

    // 클릭으로 파일 선택
    uploadArea.addEventListener('click', () => fileInput.click());

    // 드래그 앤 드롭
    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });
    uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('dragover'));
    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        if (e.dataTransfer.files.length > 0) addFiles(e.dataTransfer.files);
    });

    // 파일 선택 시
    fileInput.addEventListener('change', function() {
        if (this.files.length > 0) addFiles(this.files);
    });

    // 폼 제출 - 대용량 파일은 presigned URL로 직접 업로드
    postForm.addEventListener('submit', async function(e) {
        const hasLargeFile = selectedFiles.some(f => f.size >= 10 * 1024 * 1024);
        if (!hasLargeFile || selectedFiles.length === 0) return; // 일반 업로드

        e.preventDefault();
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>업로드 중...';

        const smallFiles = [];
        const largeFiles = [];
        selectedFiles.forEach(f => {
            if (f.size >= 10 * 1024 * 1024) largeFiles.push(f);
            else smallFiles.push(f);
        });

        try {
            uploadProgress.classList.add('active');
            let completed = 0;
            const total = largeFiles.length;

            for (const file of largeFiles) {
                // presigned URL 요청
                const presignRes = await fetch('/api/presign', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        filename: file.name,
                        content_type: file.type || 'application/octet-stream'
                    })
                });

                if (!presignRes.ok) {
                    // S3 미설정: 모든 파일 일반 업로드
                    postForm.submit();
                    return;
                }

                const presignData = await presignRes.json();

                // XHR로 직접 업로드
                await new Promise((resolve, reject) => {
                    const xhr = new XMLHttpRequest();
                    xhr.open('PUT', presignData.upload_url);
                    xhr.setRequestHeader('Content-Type', file.type || 'application/octet-stream');

                    xhr.upload.addEventListener('progress', (e) => {
                        if (e.lengthComputable) {
                            const filePct = (e.loaded / e.total) * 100;
                            const totalPct = ((completed * 100 + filePct) / total);
                            progressBar.style.width = totalPct + '%';
                            progressText.textContent = `업로드 중... ${file.name} (${completed + 1}/${total}) ${Math.round(filePct)}%`;
                        }
                    });

                    xhr.addEventListener('load', () => {
                        if (xhr.status >= 200 && xhr.status < 300) resolve();
                        else reject(new Error('Upload failed'));
                    });
                    xhr.addEventListener('error', reject);
                    xhr.send(file);
                });

                // hidden 필드에 결과 추가
                uploadedFields.innerHTML += `
                    <input type="hidden" name="uploaded_urls[]" value="${presignData.public_url}">
                    <input type="hidden" name="uploaded_names[]" value="${file.name}">
                    <input type="hidden" name="uploaded_sizes[]" value="${file.size}">
                `;
                completed++;
            }

            // 소형 파일만 fileInput에 남기기
            const dt = new DataTransfer();
            smallFiles.forEach(f => dt.items.add(f));
            fileInput.files = dt.files;

            postForm.submit();

        } catch (err) {
            console.error('Upload error:', err);
            uploadProgress.classList.remove('active');
            submitBtn.disabled = false;
            submitBtn.innerHTML = '<i class="bi bi-check-circle me-1"></i>등록';
            alert('파일 업로드에 실패했습니다. 다시 시도해주세요.');
        }
    });
});
