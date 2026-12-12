#include "module_wait.h"

#include <cwchar>
#include <iostream>
#include <string>
#include <vector>

int wmain(int argc, wchar_t** argv) {
    if (argc == 2 && std::wcscmp(argv[1], L"--child") == 0) {
        Sleep(5000);
        return 0;
    }

    wchar_t executable[MAX_PATH]{};
    const DWORD length = GetModuleFileNameW(nullptr, executable, MAX_PATH);
    if (length == 0 || length >= MAX_PATH) {
        std::wcerr << L"SIGLUS_LIVE_MODULE_WAIT_TEST_SELF_PATH_FAILED\n";
        return 2;
    }

    const std::wstring command =
        L"\"" + std::wstring(executable, length) + L"\" --child";
    std::vector<wchar_t> mutable_command(command.begin(), command.end());
    mutable_command.push_back(L'\0');

    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION child{};
    if (!CreateProcessW(executable, mutable_command.data(), nullptr, nullptr,
                        FALSE, CREATE_SUSPENDED, nullptr, nullptr,
                        &startup, &child)) {
        std::wcerr << L"SIGLUS_LIVE_MODULE_WAIT_TEST_CREATE_FAILED; win32="
                   << GetLastError() << L"\n";
        return 3;
    }

    const DWORD previous_suspend_count = ResumeThread(child.hThread);
    if (previous_suspend_count == static_cast<DWORD>(-1)) {
        const DWORD error = GetLastError();
        TerminateProcess(child.hProcess, 3);
        WaitForSingleObject(child.hProcess, 5000);
        CloseHandle(child.hThread);
        CloseHandle(child.hProcess);
        std::wcerr << L"SIGLUS_LIVE_MODULE_WAIT_TEST_RESUME_FAILED; win32="
                   << error << L"\n";
        return 4;
    }

    std::uintptr_t kernel32 = 0;
    DWORD module_error = ERROR_SUCCESS;
    const bool found = ia::siglus_live::WaitForRemoteModule(
        child.hProcess, child.dwProcessId, L"kernel32.dll",
        kernel32, 5000, module_error);

    TerminateProcess(child.hProcess, 0);
    WaitForSingleObject(child.hProcess, 5000);
    CloseHandle(child.hThread);
    CloseHandle(child.hProcess);

    if (!found || kernel32 == 0) {
        std::wcerr << L"SIGLUS_LIVE_MODULE_WAIT_TEST_FAILED; win32="
                   << module_error << L"\n";
        return 5;
    }

    std::wcout << L"SIGLUS_LIVE_MODULE_WAIT_TEST_PASS\n";
    return 0;
}
