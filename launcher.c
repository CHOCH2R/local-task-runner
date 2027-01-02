/* Windows console entry point. Keep the worker argument tail intact. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <wchar.h>
#include <config.h>

static BOOL WINAPI control(DWORD event) {
    /* Python receives the same console event and owns cleanup. */
    return event == CTRL_C_EVENT || event == CTRL_BREAK_EVENT;
}

int wmain(int argc, wchar_t **argv) {
    static wchar_t app[32768], command[32768];
    DWORD length = GetModuleFileNameW(NULL, app, ARRAYSIZE(app));
    const wchar_t *tail = GetCommandLineW();
    int quoted = 0;
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    DWORD status;
    startup.cb = sizeof(startup);
    if (!length || length >= ARRAYSIZE(app) || !wcsrchr(app, L'\\')) goto failed;
    *wcsrchr(app, L'\\') = 0;
    if (argc == 2 && !wcscmp(argv[1], L"--version") &&
        GetFileAttributesW(PYTHON) != INVALID_FILE_ATTRIBUTES) {
        puts("ltr " VERSION);
        return 0;
    }
    for (; *tail; ++tail) {
        if (*tail == L'"') quoted = !quoted;
        if (!quoted && (*tail == L' ' || *tail == L'\t')) break;
    }
    if (_snwprintf_s(command, ARRAYSIZE(command), _TRUNCATE,
                     L"\"%ls\" -X utf8 -I -S -B \"%ls\\..\\app\\__main__.py\"%ls",
                     PYTHON, app, tail) < 0) {
        SetLastError(ERROR_FILENAME_EXCED_RANGE);
        goto failed;
    }
    if (!SetConsoleCtrlHandler(control, TRUE) ||
        !CreateProcessW(PYTHON, command, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &process))
        goto failed;
    CloseHandle(process.hThread);
    if (WaitForSingleObject(process.hProcess, INFINITE) != WAIT_OBJECT_0 ||
        !GetExitCodeProcess(process.hProcess, &status)) {
        fprintf(stderr, "{\"error\":\"launcher_error\",\"message\":\"Exit unknown. Inspect the existing batch.\"}\n");
        return 1;
    }
    CloseHandle(process.hProcess);
    ExitProcess(status);
failed:
    fprintf(stderr, "{\"error\":\"launcher_error\",\"message\":\"Cannot start Python. Check the installation and command length.\",\"winerror\":%lu}\n",
            GetLastError());
    return 1;
}
