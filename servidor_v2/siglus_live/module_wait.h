#pragma once

#include <windows.h>
#include <tlhelp32.h>

#include <cstdint>
#include <cwchar>

namespace ia::siglus_live {

inline bool FindRemoteModule(DWORD process_id, const wchar_t* module_name,
                             std::uintptr_t& base, DWORD& last_error) {
    if (process_id == 0 || module_name == nullptr || *module_name == L'\0') {
        last_error = ERROR_INVALID_PARAMETER;
        return false;
    }

    HANDLE snapshot = CreateToolhelp32Snapshot(
        TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, process_id);
    if (snapshot == INVALID_HANDLE_VALUE) {
        last_error = GetLastError();
        return false;
    }

    MODULEENTRY32W entry{};
    entry.dwSize = sizeof(entry);
    if (!Module32FirstW(snapshot, &entry)) {
        last_error = GetLastError();
        CloseHandle(snapshot);
        return false;
    }

    do {
        if (_wcsicmp(entry.szModule, module_name) == 0) {
            base = reinterpret_cast<std::uintptr_t>(entry.modBaseAddr);
            last_error = ERROR_SUCCESS;
            CloseHandle(snapshot);
            return true;
        }
    } while (Module32NextW(snapshot, &entry));

    last_error = GetLastError();
    CloseHandle(snapshot);
    return false;
}

inline bool WaitForRemoteModule(HANDLE process, DWORD process_id,
                                const wchar_t* module_name,
                                std::uintptr_t& base, DWORD timeout_ms,
                                DWORD& last_error) {
    if (process == nullptr || process == INVALID_HANDLE_VALUE ||
        process_id == 0 || module_name == nullptr || *module_name == L'\0') {
        last_error = ERROR_INVALID_PARAMETER;
        return false;
    }

    const DWORD started = GetTickCount();
    for (;;) {
        const DWORD process_state = WaitForSingleObject(process, 0);
        if (process_state == WAIT_OBJECT_0) {
            last_error = ERROR_PROCESS_ABORTED;
            return false;
        }
        if (process_state == WAIT_FAILED) {
            last_error = GetLastError();
            return false;
        }

        if (FindRemoteModule(process_id, module_name, base, last_error)) {
            return true;
        }
        if (static_cast<DWORD>(GetTickCount() - started) >= timeout_ms) {
            return false;
        }
        Sleep(10);
    }
}

} // namespace ia::siglus_live
