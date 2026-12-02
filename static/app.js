(() => {
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    let csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

    const loginBox = document.getElementById("loginBox");
    const loginOverlay = document.getElementById("loginOverlay");
    const codeInput = document.getElementById("code");
    const loginErrorBox = document.getElementById("error");
    const loginSubmitBtn = document.getElementById("loginSubmitBtn");
    const attendanceListBtn = document.getElementById("attendance-list-btn");
    const closeLoginBtn = document.getElementById("closeLoginBtn");

    const attendanceForm = document.getElementById("attendance-form");
    const formErrorBox = document.getElementById("form-error");
    const submitBtn = document.getElementById("submit-btn");
    const btnText = document.getElementById("btnText");

    const popup = document.getElementById("popup");
    const popupOverlay = document.getElementById("popup-overlay");
    const closePopupBtn = document.getElementById("close-popup");

    function openLogin() {
        loginBox.classList.add("show");
        loginOverlay.classList.add("show");
        loginErrorBox.textContent = "";
        codeInput.focus();
    }

    function closeLogin() {
        loginBox.classList.remove("show");
        loginOverlay.classList.remove("show");
        loginErrorBox.textContent = "";
        codeInput.value = "";
    }

    function openPopup() {
        popupOverlay.classList.add("show");
        popup.classList.add("show");
        closePopupBtn.focus();
    }

    function closePopup() {
        popup.classList.remove("show");
        popupOverlay.classList.remove("show");
    }

    async function checkCode() {
        const code = codeInput.value.trim();

        if (!code) {
            loginErrorBox.textContent = "Enter your access code.";
            codeInput.focus();
            return;
        }

        const sheetTab = window.open("about:blank", "_blank");
        if (sheetTab) {
            sheetTab.opener = null;
            sheetTab.document.title = "Verifying access";
            sheetTab.document.body.textContent = "Verifying access code...";
        }

        loginSubmitBtn.disabled = true;
        loginSubmitBtn.textContent = "Verifying...";
        loginErrorBox.textContent = "";

        try {
            const response = await fetch("/admin/login", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrfToken,
                },
                credentials: "same-origin",
                body: JSON.stringify({ pin: code }),
            });

            const data = await response.json();

            if (data.csrf_token) {
                csrfToken = data.csrf_token;
            }

            if (response.ok && data.status === "success" && data.redirect_url) {
                closeLogin();

                if (sheetTab && !sheetTab.closed) {
                    sheetTab.location.replace(data.redirect_url);
                } else {
                    openLogin();
                    loginErrorBox.textContent =
                        "Popup blocked. Allow popups for this site and try again.";
                }
            } else {
                if (sheetTab && !sheetTab.closed) {
                    sheetTab.close();
                }
                loginErrorBox.textContent =
                    data.message || "Incorrect access code.";
            }
        } catch (error) {
            if (sheetTab && !sheetTab.closed) {
                sheetTab.close();
            }
            console.error("Admin login error:", error);
            loginErrorBox.textContent = "Unable to verify access code.";
        } finally {
            loginSubmitBtn.disabled = false;
            loginSubmitBtn.textContent = "Open sheet";
        }
    }

    attendanceListBtn.addEventListener("click", openLogin);
    closeLoginBtn.addEventListener("click", closeLogin);
    loginOverlay.addEventListener("click", closeLogin);
    loginSubmitBtn.addEventListener("click", checkCode);

    codeInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            checkCode();
        }
    });

    closePopupBtn.addEventListener("click", closePopup);
    popupOverlay.addEventListener("click", closePopup);

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            closeLogin();
            closePopup();
        }
    });

    attendanceForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        formErrorBox.textContent = "";

        const formData = new FormData(attendanceForm);
        submitBtn.disabled = true;
        btnText.textContent = "Recording...";

        try {
            const response = await fetch("/submit", {
                method: "POST",
                headers: {
                    "X-CSRF-Token": csrfToken,
                },
                credentials: "same-origin",
                body: formData,
            });

            const data = await response.json();

            if (response.ok && data.status === "success") {
                attendanceForm.reset();
                openPopup();
            } else {
                formErrorBox.textContent =
                    data.message || "Unable to record attendance.";
            }
        } catch (error) {
            console.error("Submission error:", error);
            formErrorBox.textContent =
                "Network error while recording attendance. Try again.";
        } finally {
            submitBtn.disabled = false;
            btnText.textContent = "Record attendance";
        }
    });
})();
