document.addEventListener('DOMContentLoaded', function() {
    const uploadArea = document.getElementById('uploadArea');
    const fileInput = document.getElementById('fileInput');
    const fileInfo = document.getElementById('fileInfo');
    const fileName = document.getElementById('fileName');
    const fileSize = document.getElementById('fileSize');
    const removeFile = document.getElementById('removeFile');
    const postForm = document.getElementById('postForm');
    const submitBtn = document.getElementById('submitBtn');
    const uploadProgress = document.getElementById('uploadProgress');
    const progressBar = document.getElementById('progressBar');
    const progressText = document.getElementById('progressText');

    function formatSize(bytes) {
        if (bytes < 1024) return bytes + 'B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + 'KB';
        if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + 'MB';
        return (bytes / (1024 * 1024 * 1024)).toFixed(1) + 'GB';
    }

    // 클릭으로 파일 선택
    uploadArea.addEventListener('click', () => fileInput.click());

    // 드래그 앤 드롭
    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });
    uploadArea.addEventListener('dragleave', () => {
        uploadArea.classList.remove('dragover');
    });
    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        if (e.dataTransfer.files.length > 0) {
            fileInput.files = e.dataTransfer.files;
            showFileInfo(e.dataTransfer.files[0]);
        }
    });

    // 파일 선택 시
    fileInput.addEventListener('change', function() {
        if (this.files.length > 0) {
            showFileInfo(this.files[0]);
        }
    });

    function showFileInfo(file) {
        fileName.textContent = file.name;
        fileSize.textContent = formatSize(file.size);
        fileInfo.classList.remove('d-none');
        uploadArea.style.display = 'none';
    }

    // 파일 제거
    removeFile.addEventListener('click', () => {
        fileInput.value = '';
        fileInfo.classList.add('d-none');
        uploadArea.style.display = 'block';
        document.getElementById('uploadedUrl').value = '';
        document.getElementById('uploadedName').value = '';
        document.getElementById('uploadedSize').value = '';
    });

    // 폼 제출 - 대용량 파일은 presigned URL로 직접 업로드
    postForm.addEventListener('submit', async function(e) {
        const file = fileInput.files[0];
        if (!file || file.size < 10 * 1024 * 1024) {
            // 10MB 미만: 일반 업로드
            return;
        }

        e.preventDefault();
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>업로드 중...';

        try {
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
                // S3 미설정 시 일반 업로드로 폴백
                postForm.submit();
                return;
            }

            const presignData = await presignRes.json();

            // XHR로 직접 업로드 (프로그레스 바 표시)
            uploadProgress.classList.add('active');

            await new Promise((resolve, reject) => {
                const xhr = new XMLHttpRequest();
                xhr.open('PUT', presignData.upload_url);
                xhr.setRequestHeader('Content-Type', file.type || 'application/octet-stream');

                xhr.upload.addEventListener('progress', (e) => {
                    if (e.lengthComputable) {
                        const pct = Math.round((e.loaded / e.total) * 100);
                        progressBar.style.width = pct + '%';
                        progressText.textContent = `업로드 중... ${pct}% (${formatSize(e.loaded)} / ${formatSize(e.total)})`;
                    }
                });

                xhr.addEventListener('load', () => {
                    if (xhr.status >= 200 && xhr.status < 300) {
                        resolve();
                    } else {
                        reject(new Error('Upload failed'));
                    }
                });
                xhr.addEventListener('error', reject);
                xhr.send(file);
            });

            // 업로드 완료 - hidden 필드에 URL 저장 후 폼 제출
            document.getElementById('uploadedUrl').value = presignData.public_url;
            document.getElementById('uploadedName').value = file.name;
            document.getElementById('uploadedSize').value = file.size;

            // 파일 인풋 비우고 폼 제출 (서버에 파일 다시 안 보냄)
            fileInput.value = '';
            postForm.submit();

        } catch (err) {
            console.error('Upload error:', err);
            // 실패 시 일반 업로드로 폴백
            uploadProgress.classList.remove('active');
            submitBtn.disabled = false;
            submitBtn.innerHTML = '<i class="bi bi-check-circle me-1"></i>등록';
            alert('직접 업로드에 실패했습니다. 일반 업로드로 시도합니다.');
            postForm.submit();
        }
    });
});
