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

    const matricInput = document.getElementById("matric_no");
    const confirmation = document.getElementById("name-confirmation");
    const backBtn = document.getElementById("go-back-btn");
    const checkDialog = document.getElementById("check-dialog");
    const checkMatric = document.getElementById("check-matric");
    const checkResult = document.getElementById("check-result");
    let verified = null;
    let lastMatric = "";
    let busy = false;
    let checkVersion = 0;

    function resetConfirmation() {
        verified = null;
        confirmation.hidden = true;
        matricInput.readOnly = false;
        btnText.textContent = "Find my name";
    }
    backBtn.addEventListener("click", () => {
        if (busy) return;
        resetConfirmation();
        formErrorBox.textContent = "";
        matricInput.focus();
    });
    matricInput.addEventListener("input", resetConfirmation);

    function openCheck() {
        closePopup();
        checkResult.textContent = "";
        checkMatric.value = lastMatric || matricInput.value;
        checkDialog.showModal();
        checkMatric.focus();
    }
    document.getElementById("check-attendance-btn").addEventListener("click", openCheck);
    document.getElementById("check-after-submit").addEventListener("click", openCheck);
    document.getElementById("close-check").addEventListener("click", () => checkDialog.close());
    checkDialog.addEventListener("close", () => { checkVersion++; });
    checkMatric.addEventListener("input", () => {
        checkVersion++;
        checkResult.textContent = "";
    });

    document.getElementById("check-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const version = ++checkVersion;
        const button = document.getElementById("check-submit");
        button.disabled = true;
        button.textContent = "Checking...";
        checkResult.textContent = "";
        try {
            const response = await fetch("/attendance/check", {
                method: "POST", credentials: "same-origin",
                headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
                body: JSON.stringify({ matric_no: checkMatric.value.trim() }),
            });
            const data = await response.json();
            if (version !== checkVersion) return;
            checkResult.className = response.ok && data.registered ? "check-success" : "field-help";
            checkResult.textContent = data.message || "Unable to check attendance.";
            if (response.ok && data.registered) {
                const detail = document.createElement("p");
                detail.textContent = `${data.student.full_name} Â· ${data.student.matric_no}`;
                checkResult.appendChild(detail);
            }
        } catch {
            if (version === checkVersion) checkResult.textContent = "Unable to check attendance. Please try again.";
        } finally {
            button.disabled = false;
            button.textContent = "Check";
        }
    });

    attendanceForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (busy) return;
        busy = true;
        const isConfirmation = verified !== null;
        const matric = matricInput.value.trim();
        formErrorBox.textContent = "";
        submitBtn.disabled = true;
        backBtn.disabled = true;
        matricInput.readOnly = true;
        btnText.textContent = isConfirmation ? "Recording..." : "Finding your name...";
        try {
            let response;
            if (isConfirmation) {
                const body = new FormData();
                body.set("matric_no", matric);
                body.set("confirmed", "true");
                body.set("confirmation_token", verified.token);
                response = await fetch("/submit", {
                    method: "POST", credentials: "same-origin",
                    headers: { "X-CSRF-Token": csrfToken }, body,
                });
            } else {
                response = await fetch("/roster/lookup", {
                    method: "POST", credentials: "same-origin",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
                    body: JSON.stringify({ matric_no: matric }),
                });
            }
            const data = await response.json();
            if (!response.ok) {
                formErrorBox.textContent = data.message || "Unable to continue. Please try again.";
                if (isConfirmation && [403, 409].includes(response.status)) resetConfirmation();
                return;
            }
            if (isConfirmation) {
                lastMatric = matric;
                attendanceForm.reset();
                resetConfirmation();
                openPopup();
            } else {
                verified = { token: data.confirmation_token };
                document.getElementById("student-name").textContent = data.student.full_name;
                document.getElementById("student-details").textContent =
                    `${data.student.matric_no} Â· ${data.student.department}`;
                confirmation.hidden = false;
                document.getElementById("confirm-title").focus();
            }
        } catch {
            formErrorBox.textContent = isConfirmation
                ? "Could not confirm the result. Use Check attendance before trying again."
                : "Unable to find your name right now. Please try again.";
        } finally {
            busy = false;
            submitBtn.disabled = false;
            backBtn.disabled = false;
            matricInput.readOnly = verified !== null;
            btnText.textContent = verified ? "Yes, this is me â€” record attendance" : "Find my name";
        }
    });
})();
