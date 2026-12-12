#include <windows.h>
#include <tlhelp32.h>

#include <cstdint>
#include <cwchar>
#include <cctype>
#include <iostream>
#include <string>
#include <vector>

namespace {

struct EnvironmentBackup {
    bool existed = false;
    std::wstring value;
};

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

bool FullPath(const std::wstring& input, std::wstring& output) {
    DWORD needed = GetFullPathNameW(input.c_str(), 0, nullptr, nullptr);
    if (needed == 0 || needed > 32767) return false;
    std::vector<wchar_t> buffer(needed + 1);
    const DWORD written = GetFullPathNameW(
        input.c_str(), static_cast<DWORD>(buffer.size()), buffer.data(), nullptr);
    if (written == 0 || written >= buffer.size()) return false;
    output.assign(buffer.data(), written);
    return true;
}

bool IsSupportedWorkerPe(const std::wstring& filename) {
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
    if (valid) valid = ReadFile(file, &header, sizeof(header), &read, nullptr) != FALSE &&
                       read == sizeof(header);
    WORD magic = 0;
    if (valid) valid = ReadFile(file, &magic, sizeof(magic), &read, nullptr) != FALSE &&
                       read == sizeof(magic);
    CloseHandle(file);
    return valid &&
        ((header.Machine == IMAGE_FILE_MACHINE_I386 && magic == IMAGE_NT_OPTIONAL_HDR32_MAGIC) ||
         (header.Machine == IMAGE_FILE_MACHINE_AMD64 && magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC));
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

EnvironmentBackup SaveEnvironment(const wchar_t* name) {
    EnvironmentBackup result;
    DWORD size = GetEnvironmentVariableW(name, nullptr, 0);
    if (size == 0) return result;
    std::vector<wchar_t> buffer(size);
    const DWORD copied = GetEnvironmentVariableW(
        name, buffer.data(), static_cast<DWORD>(buffer.size()));
    if (copied == 0 || copied >= buffer.size()) return result;
    result.existed = true;
    result.value.assign(buffer.data(), copied);
    return result;
}

void RestoreEnvironment(const wchar_t* name, const EnvironmentBackup& saved) {
    SetEnvironmentVariableW(name, saved.existed ? saved.value.c_str() : nullptr);
}

bool IsOrdinaryFile(const std::wstring& path) {
    const DWORD attributes = GetFileAttributesW(path.c_str());
    return attributes != INVALID_FILE_ATTRIBUTES &&
        (attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) == 0;
}

bool FindGameEngine(const std::wstring& root, std::wstring& engine) {
    const wchar_t* preferred[] = {
        L"SiglusEngine.exe",
        L"SiglusEngine_SteamEN.exe",
    };
    for (const wchar_t* name : preferred) {
        const std::wstring candidate = root + L"\\" + name;
        if (IsOrdinaryFile(candidate) && Is32BitPe(candidate)) {
            return FullPath(candidate, engine);
        }
    }

    WIN32_FIND_DATAW data{};
    const std::wstring pattern = root + L"\\SiglusEngine*.exe";
    HANDLE find = FindFirstFileW(pattern.c_str(), &data);
    if (find == INVALID_HANDLE_VALUE) return false;
    std::wstring found;
    unsigned matches = 0;
    do {
        if ((data.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) != 0)
            continue;
        const std::wstring candidate = root + L"\\" + data.cFileName;
        if (!Is32BitPe(candidate)) continue;
        found = candidate;
        ++matches;
    } while (FindNextFileW(find, &data));
    FindClose(find);
    return matches == 1 && FullPath(found, engine);
}

bool ReadRuntimeFingerprint(const std::wstring& receipt_path, std::wstring& fingerprint,
                            std::wstring& cache_key) {
    HANDLE file = CreateFileW(receipt_path.c_str(), GENERIC_READ,
        FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(file, &size) || size.QuadPart <= 0 || size.QuadPart > 128 * 1024) {
        CloseHandle(file);
        return false;
    }
    std::vector<char> raw(static_cast<std::size_t>(size.QuadPart));
    DWORD read = 0;
    const bool ok = ReadFile(file, raw.data(), static_cast<DWORD>(raw.size()), &read, nullptr) != FALSE &&
        read == raw.size();
    CloseHandle(file);
    if (!ok) return false;
    const std::string json(raw.begin(), raw.end());
    if (json.find("\\"state\\": \\"active\\"") == std::string::npos &&
        json.find("\\"state\\":\\"active\\"") == std::string::npos) return false;
    const std::string key = "\\"runtime_fingerprint\\"";
    std::size_t position = json.find(key);
    if (position == std::string::npos) return false;
    position = json.find(':', position + key.size());
    if (position == std::string::npos) return false;
    position = json.find('"', position + 1);
    if (position == std::string::npos) return false;
    const std::size_t end = json.find('"', position + 1);
    if (end == std::string::npos || end - position != 65) return false;
    fingerprint.clear();
    for (std::size_t i = position + 1; i < end; ++i) {
        const unsigned char value = static_cast<unsigned char>(json[i]);
        if (!std::isxdigit(value)) return false;
        fingerprint.push_back(static_cast<wchar_t>(std::tolower(value)));
    }
    if (fingerprint.size() != 64) return false;
    const std::string cache_marker = "\\"cache_key\\"";
    std::size_t cache_position = json.find(cache_marker);
    if (cache_position == std::string::npos) return false;
    cache_position = json.find(':', cache_position + cache_marker.size());
    if (cache_position == std::string::npos) return false;
    cache_position = json.find('"', cache_position + 1);
    if (cache_position == std::string::npos) return false;
    const std::size_t cache_end = json.find('"', cache_position + 1);
    if (cache_end == std::string::npos || cache_end - cache_position != 65) return false;
    cache_key.clear();
    for (std::size_t i = cache_position + 1; i < cache_end; ++i) {
        const unsigned char value = static_cast<unsigned char>(json[i]);
        if (!std::isxdigit(value)) return false;
        cache_key.push_back(static_cast<wchar_t>(std::tolower(value)));
    }
    return cache_key.size() == 64;
}

bool IsOrdinaryCacheDirectory(const std::wstring& path) {
    const DWORD attributes = GetFileAttributesW(path.c_str());
    return attributes != INVALID_FILE_ATTRIBUTES &&
           (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0 &&
           (attributes & FILE_ATTRIBUTE_REPARSE_POINT) == 0;
}

} // namespace

int wmain(int argc, wchar_t** argv) {
    const std::wstring self_directory = SelfDirectory();
    if (self_directory.empty()) {
        std::wcerr << L"SIGLUS_LIVE_LAUNCHER_PATH_INVALID\\n";
        return 2;
    }
    std::wstring root = self_directory;
    while (!root.empty() && (root.back() == L'\\\\' || root.back() == L'/')) root.pop_back();

    const std::wstring adapter_parent = root + L"\\\\IA Traductora";
    const std::wstring adapter_directory = adapter_parent + L"\\\\SIGLUS";
    const std::wstring dll_path = adapter_directory + L"\\\\siglus-live-hook.dll";
    const DWORD parent_attributes = GetFileAttributesW(adapter_parent.c_str());
    const DWORD directory_attributes = GetFileAttributesW(adapter_directory.c_str());
    const DWORD dll_attributes = GetFileAttributesW(dll_path.c_str());
    if (parent_attributes == INVALID_FILE_ATTRIBUTES ||
        (parent_attributes & FILE_ATTRIBUTE_DIRECTORY) == 0 ||
        (parent_attributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0 ||
        directory_attributes == INVALID_FILE_ATTRIBUTES ||
        (directory_attributes & FILE_ATTRIBUTE_DIRECTORY) == 0 ||
        (directory_attributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0 ||
        dll_attributes == INVALID_FILE_ATTRIBUTES ||
        (dll_attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) != 0) {
        std::wcerr << L"SIGLUS_LIVE_HOOK_DLL_MISSING_OR_UNSAFE\\n";
        return 2;
    }

    std::wstring engine;
    std::wstring worker;
    std::wstring cache_root;
    std::vector<std::wstring> game_arguments;
    if (argc == 1) {
        if (!FindGameEngine(root, engine)) {
            std::wcerr << L"SIGLUS_LIVE_ENGINE_NOT_FOUND_IN_GAME_FOLDER\\n";
            return 2;
        }
        std::wstring fingerprint;
        std::wstring cache_key;
        const std::wstring receipt = adapter_directory + L"\\\\install-v1.json";
        if (!ReadRuntimeFingerprint(receipt, fingerprint, cache_key)) {
            std::wcerr << L"SIGLUS_LIVE_INSTALL_RECEIPT_INVALID_OR_NOT_ACTIVE\\n";
            return 2;
        }
        worker = adapter_directory + L"\\\\runtime\\\\" + fingerprint +
            L"\\\\engine\\\\IATraductoraSiglus.exe";
        cache_root = adapter_directory + L"\\\\.local\\\\" + cache_key;
        if (!FullPath(worker, worker) || !FullPath(cache_root, cache_root)) {
            std::wcerr << L"SIGLUS_LIVE_LOCAL_PATH_INVALID\\n";
            return 2;
        }
    } else {
        if (!FullPath(argv[1], engine) || !Is32BitPe(engine)) {
            std::wcerr << L"SIGLUS_LIVE_ENGINE_MUST_BE_X86_PE\\n";
            return 2;
        }
        bool after_separator = false;
        for (int i = 2; i < argc; ++i) {
            if (!after_separator && std::wcscmp(argv[i], L"--") == 0) {
                after_separator = true;
                continue;
            }
            if (after_separator) {
                game_arguments.emplace_back(argv[i]);
            } else if (std::wcscmp(argv[i], L"--worker") == 0 && i + 1 < argc) {
                if (!FullPath(argv[++i], worker)) return 64;
            } else if (std::wcscmp(argv[i], L"--cache-root") == 0 && i + 1 < argc) {
                if (!FullPath(argv[++i], cache_root)) return 64;
            } else {
                std::wcerr << L"SIGLUS_LIVE_ARGUMENT_INVALID\\n";
                return 64;
            }
        }
    }

    if (worker.empty() != cache_root.empty()) {
        std::wcerr << L"SIGLUS_LIVE_WORKER_AND_CACHE_REQUIRED_TOGETHER\\n";
        return 64;
    }
    if (worker.empty() || !IsOrdinaryFile(worker) ||
        !IsSupportedWorkerPe(worker) || !IsOrdinaryCacheDirectory(cache_root)) {
        std::wcerr << L"SIGLUS_LIVE_WORKER_OR_CACHE_INVALID\\n";
        return 2;
    }

    std::wstring command_line = QuoteArgument(engine);
    for (const auto& argument : game_arguments) {
        command_line += L" ";
        command_line += QuoteArgument(argument);
    }
    std::vector<wchar_t> mutable_command(command_line.begin(), command_line.end());
    mutable_command.push_back(L'\\0');

    const EnvironmentBackup old_worker = SaveEnvironment(L"IA_SIGLUS_LIVE_WORKER");
    const EnvironmentBackup old_cache = SaveEnvironment(L"IA_SIGLUS_LIVE_CACHE");
    SetEnvironmentVariableW(L"IA_SIGLUS_LIVE_WORKER", worker.c_str());
    SetEnvironmentVariableW(L"IA_SIGLUS_LIVE_CACHE", cache_root.c_str());

    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process_info{};
    const std::wstring working_directory = DirectoryOf(engine);
    const BOOL created = CreateProcessW(
        engine.c_str(), mutable_command.data(), nullptr, nullptr, FALSE,
        CREATE_SUSPENDED, nullptr,
        working_directory.empty() ? nullptr : working_directory.c_str(),
        &startup, &process_info);

    RestoreEnvironment(L"IA_SIGLUS_LIVE_WORKER", old_worker);
    RestoreEnvironment(L"IA_SIGLUS_LIVE_CACHE", old_cache);

    if (!created) {
        std::wcerr << L"SIGLUS_LIVE_CREATE_PROCESS_FAILED: "
                   << GetLastError() << L"\\n";
        return 2;
    }

    wchar_t event_name[96]{};
    swprintf_s(event_name, L"Local\\\\IA_SIGLUS_LIVE_READY_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE ready = CreateEventW(nullptr, TRUE, FALSE, event_name);
    wchar_t installed_name[96]{};
    swprintf_s(installed_name, L"Local\\\\IA_SIGLUS_LIVE_INSTALLED_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE installed = CreateEventW(nullptr, TRUE, FALSE, installed_name);
    wchar_t worker_ready_name[96]{};
    swprintf_s(worker_ready_name, L"Local\\\\IA_SIGLUS_LIVE_WORKER_READY_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE worker_ready = CreateEventW(nullptr, TRUE, FALSE, worker_ready_name);
    wchar_t worker_started_name[96]{};
    swprintf_s(worker_started_name, L"Local\\\\IA_SIGLUS_LIVE_WORKER_STARTED_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE worker_started = CreateEventW(nullptr, TRUE, FALSE, worker_started_name);

    std::wcout << L"SIGLUS_LIVE_WORKER_STARTING\\n" << std::flush;
    const bool injected = InjectProbeDll(
        process_info.hProcess, process_info.dwProcessId, dll_path);

    bool initialized = false;
    if (injected && ready) {
        initialized = WaitForSingleObject(ready, 12000) == WAIT_OBJECT_0;
    }
    const bool hook_installed = initialized && installed &&
        WaitForSingleObject(installed, 0) == WAIT_OBJECT_0;

    const bool worker_started_ok = hook_installed && worker_started &&
        WaitForSingleObject(worker_started, 0) == WAIT_OBJECT_0;
    const bool worker_is_ready = worker_started_ok && worker_ready &&
        WaitForSingleObject(worker_ready, 0) == WAIT_OBJECT_0;
    if (!injected) {
        std::wcerr << L"SIGLUS_LIVE_INJECTION_FAILED; original game was not started.\\n";
    } else if (!hook_installed) {
        std::wcerr << L"SIGLUS_LIVE_HOOK_NOT_INSTALLED; original game was not started.\\n";
    } else if (!worker_started_ok) {
        std::wcerr << L"SIGLUS_LIVE_WORKER_START_FAILED; original game was not started.\\n";
    } else if (!worker_is_ready) {
        std::wcerr << L"SIGLUS_LIVE_WORKER_NOT_READY; private translation pipe was not confirmed; original game was not started.\\n";
    }

    if (!injected || !hook_installed || !worker_started_ok || !worker_is_ready) {
        if (worker_started) CloseHandle(worker_started);
        if (worker_ready) CloseHandle(worker_ready);
        if (installed) CloseHandle(installed);
        if (ready) CloseHandle(ready);
        TerminateProcess(process_info.hProcess, 2);
        WaitForSingleObject(process_info.hProcess, 5000);
        CloseHandle(process_info.hThread);
        CloseHandle(process_info.hProcess);
        return 2;
    }

    std::wcout << L"SIGLUS_LIVE_HOOK_INSTALLED\\n"
                  L"SIGLUS_LIVE_WORKER_STARTED\\n"
                  L"SIGLUS_LIVE_WORKER_READY; private pipe connected and cache snapshot checked.\\n"
               << std::flush;

    if (worker_started) CloseHandle(worker_started);
    if (worker_ready) CloseHandle(worker_ready);
    if (installed) CloseHandle(installed);
    if (ready) CloseHandle(ready);
    ResumeThread(process_info.hThread);
    CloseHandle(process_info.hThread);

    WaitForSingleObject(process_info.hProcess, INFINITE);
    DWORD exit_code = 0;
    GetExitCodeProcess(process_info.hProcess, &exit_code);
    CloseHandle(process_info.hProcess);

    std::wcout << L"Diagnostic log: "
               << TempLogPath(process_info.dwProcessId) << L"\\n";
    return injected ? static_cast<int>(exit_code) : 2;
}
