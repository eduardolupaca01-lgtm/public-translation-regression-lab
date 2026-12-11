#include <windows.h>
#include <tlhelp32.h>

#include <cwchar>
#include <iostream>
#include <string>
#include <vector>

namespace {

std::wstring QuoteArgument(const std::wstring& value) {
    if (value.empty()) return L"\"\"";
    if (value.find_first_of(L" \t\n\v\"") == std::wstring::npos) return value;

    std::wstring quoted = L"\"";
    std::size_t slashes = 0;
    for (wchar_t c : value) {
        if (c == L'\\') {
            ++slashes;
        } else if (c == L'"') {
            quoted.append(slashes * 2 + 1, L'\\');
            quoted += L'"';
            slashes = 0;
        } else {
            quoted.append(slashes, L'\\');
            slashes = 0;
            quoted += c;
        }
    }
    quoted.append(slashes * 2, L'\\');
    quoted += L'"';
    return quoted;
}

std::wstring DirectoryOf(const std::wstring& path) {
    const auto slash = path.find_last_of(L"\\/");
    if (slash == std::wstring::npos) return {};
    return path.substr(0, slash);
}

bool Is32BitPe(const std::wstring& filename) {
    HANDLE file = CreateFileW(filename.c_str(), GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;

    IMAGE_DOS_HEADER dos{};
    DWORD read = 0;
    bool valid = ReadFile(file, &dos, sizeof(dos), &read, nullptr) &&
                 read == sizeof(dos) && dos.e_magic == IMAGE_DOS_SIGNATURE &&
                 dos.e_lfanew > 0;

    LARGE_INTEGER position{};
    position.QuadPart = dos.e_lfanew;
    DWORD signature = 0;
    IMAGE_FILE_HEADER header{};
    if (valid) valid = SetFilePointerEx(file, position, nullptr, FILE_BEGIN) != FALSE;
    if (valid) valid = ReadFile(file, &signature, sizeof(signature), &read, nullptr) &&
                       read == sizeof(signature) && signature == IMAGE_NT_SIGNATURE;
    if (valid) valid = ReadFile(file, &header, sizeof(header), &read, nullptr) &&
                       read == sizeof(header) && header.Machine == IMAGE_FILE_MACHINE_I386;
    CloseHandle(file);
    return valid;
}

bool FindRemoteModule(DWORD process_id, const wchar_t* module_name,
                      std::uintptr_t& base) {
    HANDLE snapshot = CreateToolhelp32Snapshot(
        TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, process_id);
    if (snapshot == INVALID_HANDLE_VALUE) return false;

    MODULEENTRY32W entry{};
    entry.dwSize = sizeof(entry);
    bool found = false;
    if (Module32FirstW(snapshot, &entry)) {
        do {
            if (_wcsicmp(entry.szModule, module_name) == 0) {
                base = reinterpret_cast<std::uintptr_t>(entry.modBaseAddr);
                found = true;
                break;
            }
        } while (Module32NextW(snapshot, &entry));
    }
    CloseHandle(snapshot);
    return found;
}

bool InjectProbeDll(HANDLE process, DWORD process_id,
                    const std::wstring& dll_path) {
    std::uintptr_t remote_kernel32 = 0;
    if (!FindRemoteModule(process_id, L"kernel32.dll", remote_kernel32)) {
        std::wcerr << L"SIGLUS_LIVE_KERNEL32_NOT_FOUND\n";
        return false;
    }

    HMODULE local_kernel32 = GetModuleHandleW(L"kernel32.dll");
    if (!local_kernel32) return false;
    const auto local_load_library = reinterpret_cast<std::uintptr_t>(
        GetProcAddress(local_kernel32, "LoadLibraryW"));
    if (!local_load_library) return false;

    const auto remote_load_library = reinterpret_cast<LPTHREAD_START_ROUTINE>(
        remote_kernel32 + (local_load_library -
            reinterpret_cast<std::uintptr_t>(local_kernel32)));

    const SIZE_T bytes = (dll_path.size() + 1) * sizeof(wchar_t);
    void* remote_path = VirtualAllocEx(process, nullptr, bytes,
        MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote_path) return false;

    SIZE_T written = 0;
    const bool copied = WriteProcessMemory(
        process, remote_path, dll_path.c_str(), bytes, &written) != FALSE &&
        written == bytes;
    if (!copied) {
        VirtualFreeEx(process, remote_path, 0, MEM_RELEASE);
        return false;
    }

    HANDLE remote_thread = CreateRemoteThread(
        process, nullptr, 0, remote_load_library, remote_path, 0, nullptr);
    if (!remote_thread) {
        VirtualFreeEx(process, remote_path, 0, MEM_RELEASE);
        return false;
    }

    const DWORD wait = WaitForSingleObject(remote_thread, 15000);
    DWORD module_result = 0;
    const bool loaded = wait == WAIT_OBJECT_0 &&
        GetExitCodeThread(remote_thread, &module_result) != FALSE &&
        module_result != 0;

    CloseHandle(remote_thread);
    VirtualFreeEx(process, remote_path, 0, MEM_RELEASE);
    return loaded;
}

std::wstring SelfDirectory() {
    wchar_t path[MAX_PATH]{};
    const DWORD length = GetModuleFileNameW(nullptr, path, MAX_PATH);
    if (length == 0 || length >= MAX_PATH) return {};
    std::wstring result(path, length);
    const auto slash = result.find_last_of(L"\\/");
    if (slash == std::wstring::npos) return {};
    result.resize(slash + 1);
    return result;
}

std::wstring TempLogPath(DWORD process_id) {
    wchar_t temp[MAX_PATH]{};
    const DWORD length = GetTempPathW(MAX_PATH, temp);
    if (length == 0 || length >= MAX_PATH) return {};
    wchar_t filename[96]{};
    swprintf_s(filename, L"IA-SIGLUS-LIVE-%lu.jsonl",
               static_cast<unsigned long>(process_id));
    return std::wstring(temp) + filename;
}

} // namespace

int wmain(int argc, wchar_t** argv) {
    if (argc < 2) {
        std::wcerr << L"Usage: SIGLUS-LIVE-PROBE.exe <SiglusEngine.exe> [game arguments...]\n";
        return 64;
    }

    const std::wstring engine = argv[1];
    if (!Is32BitPe(engine)) {
        std::wcerr << L"SIGLUS_LIVE_ENGINE_MUST_BE_X86_PE\n";
        return 2;
    }

    const std::wstring directory = SelfDirectory();
    if (directory.empty()) {
        std::wcerr << L"SIGLUS_LIVE_LAUNCHER_PATH_INVALID\n";
        return 2;
    }
    const std::wstring dll_path = directory + L"siglus-live-hook.dll";
    const DWORD attributes = GetFileAttributesW(dll_path.c_str());
    if (attributes == INVALID_FILE_ATTRIBUTES ||
        (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0) {
        std::wcerr << L"SIGLUS_LIVE_HOOK_DLL_MISSING\n";
        return 2;
    }

    std::wstring command_line = QuoteArgument(engine);
    for (int i = 2; i < argc; ++i) {
        command_line += L" ";
        command_line += QuoteArgument(argv[i]);
    }
    std::vector<wchar_t> mutable_command(command_line.begin(), command_line.end());
    mutable_command.push_back(L'\0');

    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process_info{};

    const std::wstring working_directory = DirectoryOf(engine);
    if (!CreateProcessW(engine.c_str(), mutable_command.data(), nullptr, nullptr,
                        FALSE, CREATE_SUSPENDED, nullptr,
                        working_directory.empty() ? nullptr : working_directory.c_str(),
                        &startup, &process_info)) {
        std::wcerr << L"SIGLUS_LIVE_CREATE_PROCESS_FAILED: "
                   << GetLastError() << L"\n";
        return 2;
    }

    wchar_t event_name[96]{};
    swprintf_s(event_name, L"Local\\IA_SIGLUS_LIVE_READY_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE ready = CreateEventW(nullptr, TRUE, FALSE, event_name);

    const bool injected = InjectProbeDll(
        process_info.hProcess, process_info.dwProcessId, dll_path);

    bool probe_ready = false;
    if (injected && ready) {
        probe_ready = WaitForSingleObject(ready, 8000) == WAIT_OBJECT_0;
    }

    if (!injected) {
        std::wcerr << L"SIGLUS_LIVE_INJECTION_FAILED; starting the original game without the probe.\n";
    } else if (!probe_ready) {
        std::wcerr << L"SIGLUS_LIVE_PROBE_NOT_CONFIRMED; starting the original game unchanged.\n";
    } else {
        std::wcout << L"SIGLUS_LIVE_PROBE_READY; inspect the JSONL diagnostic after closing the game.\n";
    }

    if (ready) CloseHandle(ready);
    ResumeThread(process_info.hThread);
    CloseHandle(process_info.hThread);

    WaitForSingleObject(process_info.hProcess, INFINITE);
    DWORD exit_code = 0;
    GetExitCodeProcess(process_info.hProcess, &exit_code);
    CloseHandle(process_info.hProcess);

    std::wcout << L"Diagnostic log: "
               << TempLogPath(process_info.dwProcessId) << L"\n";
    return injected ? static_cast<int>(exit_code) : 2;
}
