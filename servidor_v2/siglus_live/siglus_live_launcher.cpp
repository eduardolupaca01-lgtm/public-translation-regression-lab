#include <windows.h>
#include <bcrypt.h>

#include "module_wait.h"

#include <cstdint>
#include <cstring>
#include <cwchar>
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

bool InjectProbeDll(HANDLE process, DWORD process_id,
                    const std::wstring& dll_path) {
    std::uintptr_t remote_kernel32 = 0;
    DWORD module_error = ERROR_SUCCESS;
    if (!ia::siglus_live::WaitForRemoteModule(
            process, process_id, L"kernel32.dll", remote_kernel32,
            15000, module_error)) {
        std::wcerr << L"SIGLUS_LIVE_KERNEL32_NOT_FOUND_AFTER_WAIT; win32="
                   << module_error << L"\n";
        return false;
    }

    HMODULE local_kernel32 = GetModuleHandleW(L"kernel32.dll");
    if (!local_kernel32) {
        std::wcerr << L"SIGLUS_LIVE_LOCAL_KERNEL32_NOT_FOUND; win32="
                   << GetLastError() << L"\n";
        return false;
    }
    const FARPROC local_load_library =
        GetProcAddress(local_kernel32, "LoadLibraryW");
    if (!local_load_library) {
        std::wcerr << L"SIGLUS_LIVE_LOCAL_LOADLIBRARY_NOT_FOUND; win32="
                   << GetLastError() << L"\n";
        return false;
    }

    // LoadLibraryW can be forwarded by kernel32 to KernelBase. Resolve the
    // module that actually owns the address instead of assuming the RVA is
    // relative to kernel32.dll.
    HMODULE local_load_library_owner = nullptr;
    if (!GetModuleHandleExW(
            GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
            reinterpret_cast<LPCWSTR>(local_load_library),
            &local_load_library_owner)) {
        std::wcerr << L"SIGLUS_LIVE_LOADLIBRARY_OWNER_NOT_FOUND; win32="
                   << GetLastError() << L"\n";
        return false;
    }

    wchar_t owner_path[MAX_PATH]{};
    const DWORD owner_path_length = GetModuleFileNameW(
        local_load_library_owner, owner_path, MAX_PATH);
    if (owner_path_length == 0 || owner_path_length >= MAX_PATH) {
        std::wcerr << L"SIGLUS_LIVE_LOADLIBRARY_OWNER_PATH_INVALID; win32="
                   << GetLastError() << L"\n";
        return false;
    }
    std::wstring owner_name(owner_path, owner_path_length);
    const auto owner_separator = owner_name.find_last_of(L"\\/");
    if (owner_separator != std::wstring::npos) {
        owner_name.erase(0, owner_separator + 1);
    }
    if (owner_name.empty()) {
        std::wcerr << L"SIGLUS_LIVE_LOADLIBRARY_OWNER_NAME_INVALID\n";
        return false;
    }

    std::uintptr_t remote_owner = 0;
    if (!ia::siglus_live::WaitForRemoteModule(
            process, process_id, owner_name.c_str(), remote_owner,
            5000, module_error)) {
        std::wcerr << L"SIGLUS_LIVE_LOADLIBRARY_OWNER_NOT_IN_TARGET; module="
                   << owner_name << L"; win32=" << module_error << L"\n";
        return false;
    }

    const std::uintptr_t local_owner_base =
        reinterpret_cast<std::uintptr_t>(local_load_library_owner);
    const std::uintptr_t local_load_library_address =
        reinterpret_cast<std::uintptr_t>(local_load_library);
    if (local_load_library_address < local_owner_base) {
        std::wcerr << L"SIGLUS_LIVE_LOADLIBRARY_OWNER_OFFSET_INVALID\n";
        return false;
    }
    const std::uintptr_t load_library_rva =
        local_load_library_address - local_owner_base;
    const auto remote_load_library =
        reinterpret_cast<LPTHREAD_START_ROUTINE>(remote_owner + load_library_rva);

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

bool IsOrdinaryCacheDirectory(const std::wstring& path) {
    const DWORD attributes = GetFileAttributesW(path.c_str());
    return attributes != INVALID_FILE_ATTRIBUTES &&
           (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0 &&
           (attributes & FILE_ATTRIBUTE_REPARSE_POINT) == 0;
}

bool ReadJsonString(const std::string& json, const char* key, std::string& value) {
    const std::string marker = std::string("\"") + key + "\"";
    std::size_t position = json.find(marker);
    if (position == std::string::npos) return false;
    position = json.find(':', position + marker.size());
    if (position == std::string::npos) return false;
    position = json.find('"', position + 1);
    if (position == std::string::npos) return false;
    value.clear();
    for (std::size_t i = position + 1; i < json.size(); ++i) {
        const char ch = json[i];
        if (ch == '"') return true;
        if (ch == '\\') {
            if (++i >= json.size()) return false;
            const char escaped = json[i];
            if (escaped != '"' && escaped != '\\' && escaped != '/') return false;
            value.push_back(escaped);
        } else {
            if (static_cast<unsigned char>(ch) < 0x20) return false;
            value.push_back(ch);
        }
    }
    return false;
}

bool ReadJsonUnsigned(const std::string& json, const char* key, DWORD& value) {
    const std::string marker = std::string("\"") + key + "\"";
    std::size_t position = json.find(marker);
    if (position == std::string::npos) return false;
    position = json.find(':', position + marker.size());
    if (position == std::string::npos) return false;
    ++position;
    while (position < json.size() &&
           (json[position] == ' ' || json[position] == '\t' ||
            json[position] == '\r' || json[position] == '\n')) ++position;
    if (position >= json.size() || json[position] < '0' || json[position] > '9') return false;
    unsigned long long parsed = 0;
    while (position < json.size() && json[position] >= '0' && json[position] <= '9') {
        parsed = parsed * 10 + static_cast<unsigned long long>(json[position] - '0');
        if (parsed > 1000000ULL) return false;
        ++position;
    }
    value = static_cast<DWORD>(parsed);
    return true;
}

bool IsHexDigest(const std::string& value) {
    if (value.size() != 64) return false;
    for (unsigned char ch : value) {
        if (!((ch >= '0' && ch <= '9') ||
              (ch >= 'a' && ch <= 'f') ||
              (ch >= 'A' && ch <= 'F'))) return false;
    }
    return true;
}

bool IsSafeEngineName(const std::string& value) {
    if (value.size() < 16 || value.rfind("SiglusEngine", 0) != 0 ||
        value.find_first_of("/\\:") != std::string::npos ||
        value.size() < 4 || _stricmp(value.c_str() + value.size() - 4, ".exe") != 0) {
        return false;
    }
    for (unsigned char ch : value) {
        if (!((ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') ||
              (ch >= '0' && ch <= '9') || ch == '_' || ch == '-' || ch == '.')) {
            return false;
        }
    }
    return value.find("..") == std::string::npos;
}

bool ReadFileBounded(const std::wstring& filename, std::string& contents,
                     DWORD maximum_bytes) {
    HANDLE file = CreateFileW(filename.c_str(), GENERIC_READ, FILE_SHARE_READ,
        nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(file, &size) || size.QuadPart <= 0 ||
        size.QuadPart > maximum_bytes) {
        CloseHandle(file);
        return false;
    }
    contents.resize(static_cast<std::size_t>(size.QuadPart));
    DWORD read = 0;
    const bool ok = ReadFile(file, contents.data(),
        static_cast<DWORD>(contents.size()), &read, nullptr) != FALSE &&
        read == contents.size();
    CloseHandle(file);
    return ok;
}

bool ReadScenePatchCounters(const std::wstring& patch_root,
                           DWORD& patched_scenes, DWORD& patched_strings) {
    patched_scenes = 0;
    patched_strings = 0;
    const std::wstring manifest_path = patch_root + L"\\scene-patches.json";
    const DWORD attributes = GetFileAttributesW(manifest_path.c_str());
    if (attributes == INVALID_FILE_ATTRIBUTES) {
        const DWORD error = GetLastError();
        return error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND;
    }
    if ((attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) != 0)
        return false;
    std::string json, schema;
    return ReadFileBounded(manifest_path, json, 1024 * 1024) &&
           ReadJsonString(json, "schema", schema) &&
           schema == "ia-siglus-live-scene-patches-v1" &&
           ReadJsonUnsigned(json, "patched_scenes", patched_scenes) &&
           ReadJsonUnsigned(json, "patched_strings", patched_strings);
}

bool Sha256File(const std::wstring& filename, std::string& digest) {
    HANDLE file = CreateFileW(filename.c_str(), GENERIC_READ,
        FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;

    BCRYPT_ALG_HANDLE algorithm = nullptr;
    BCRYPT_HASH_HANDLE hash = nullptr;
    DWORD object_length = 0, result_length = 0, hash_length = 0;
    std::vector<unsigned char> object;
    std::vector<unsigned char> output;
    bool ok = BCryptOpenAlgorithmProvider(
        &algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) >= 0;
    if (ok) ok = BCryptGetProperty(algorithm, BCRYPT_OBJECT_LENGTH,
        reinterpret_cast<PUCHAR>(&object_length), sizeof(object_length),
        &result_length, 0) >= 0;
    if (ok) ok = BCryptGetProperty(algorithm, BCRYPT_HASH_LENGTH,
        reinterpret_cast<PUCHAR>(&hash_length), sizeof(hash_length),
        &result_length, 0) >= 0 && hash_length == 32;
    if (ok) {
        object.resize(object_length);
        output.resize(hash_length);
        ok = BCryptCreateHash(algorithm, &hash, object.data(), object_length,
            nullptr, 0, 0) >= 0;
    }

    std::vector<unsigned char> buffer(1024 * 1024);
    while (ok) {
        DWORD read = 0;
        if (!ReadFile(file, buffer.data(), static_cast<DWORD>(buffer.size()),
                      &read, nullptr)) {
            ok = false;
            break;
        }
        if (read == 0) break;
        ok = BCryptHashData(hash, buffer.data(), read, 0) >= 0;
    }
    if (ok) ok = BCryptFinishHash(hash, output.data(), hash_length, 0) >= 0;
    if (hash) BCryptDestroyHash(hash);
    if (algorithm) BCryptCloseAlgorithmProvider(algorithm, 0);
    CloseHandle(file);
    if (!ok) return false;

    static const char hex[] = "0123456789abcdef";
    digest.clear();
    digest.reserve(64);
    for (unsigned char byte : output) {
        digest.push_back(hex[(byte >> 4) & 0x0f]);
        digest.push_back(hex[byte & 0x0f]);
    }
    return digest.size() == 64;
}

bool ReadInstalledLaunchConfig(const std::wstring& game_directory,
                               std::wstring& engine,
                               std::wstring& worker,
                               std::wstring& cli,
                               std::wstring& cache_root) {
    const std::wstring receipt_path =
        game_directory + L"IA Traductora\\SIGLUS\\install-v1.json";
    std::string json, schema, state, engine_name, engine_sha, fingerprint, cache_key;
    if (!ReadFileBounded(receipt_path, json, 128 * 1024) ||
        !ReadJsonString(json, "schema", schema) ||
        !ReadJsonString(json, "state", state) ||
        !ReadJsonString(json, "engine_name", engine_name) ||
        !ReadJsonString(json, "engine_sha256", engine_sha) ||
        !ReadJsonString(json, "runtime_fingerprint", fingerprint) ||
        !ReadJsonString(json, "cache_key", cache_key) ||
        schema != "ia-siglus-live-install-v1" || state != "active" ||
        !IsSafeEngineName(engine_name) || !IsHexDigest(engine_sha) ||
        !IsHexDigest(fingerprint) || !IsHexDigest(cache_key)) {
        return false;
    }

    const std::wstring wide_name(engine_name.begin(), engine_name.end());
    if (!FullPath(game_directory + wide_name, engine) || !Is32BitPe(engine)) return false;
    std::string actual_engine_sha;
    if (!Sha256File(engine, actual_engine_sha) ||
        _stricmp(actual_engine_sha.c_str(), engine_sha.c_str()) != 0) return false;

    DWORD needed = GetEnvironmentVariableW(L"LOCALAPPDATA", nullptr, 0);
    if (needed == 0 || needed > 32767) return false;
    std::vector<wchar_t> local_app_data(needed);
    DWORD copied = GetEnvironmentVariableW(
        L"LOCALAPPDATA", local_app_data.data(),
        static_cast<DWORD>(local_app_data.size()));
    if (copied == 0 || copied >= local_app_data.size()) return false;
    const std::wstring local_root(local_app_data.data(), copied);
    const std::wstring wide_fingerprint(fingerprint.begin(), fingerprint.end());
    const std::wstring wide_cache_key(cache_key.begin(), cache_key.end());
    const std::wstring worker_path = local_root +
        L"\\IA Traductora\\Siglus\\" + wide_fingerprint +
        L"\\engine\\IATraductoraSiglus.exe";
    const std::wstring cache_path = local_root +
        L"\\IA Traductora\\SiglusBeta\\" + wide_cache_key;
    if (!FullPath(worker_path, worker) || !FullPath(cache_path, cache_root)) return false;
    const std::wstring cli_path = DirectoryOf(worker) + L"\\siglus-ssu.exe";
    if (!FullPath(cli_path, cli)) return false;
    return IsSupportedWorkerPe(worker) && IsSupportedWorkerPe(cli) &&
           IsOrdinaryCacheDirectory(cache_root);
}


bool RunWorkerCommand(const std::wstring& worker, const std::wstring& arguments,
                      DWORD timeout_ms) {
    if (!IsSupportedWorkerPe(worker)) return false;
    std::wstring command_line = QuoteArgument(worker) + L" " + arguments;
    std::vector<wchar_t> mutable_command(command_line.begin(), command_line.end());
    mutable_command.push_back(L'\0');
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    startup.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
    startup.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION process{};
    const std::wstring working_directory = DirectoryOf(worker);
    if (!CreateProcessW(worker.c_str(), mutable_command.data(), nullptr, nullptr,
                        TRUE, CREATE_NO_WINDOW, nullptr,
                        working_directory.empty() ? nullptr : working_directory.c_str(),
                        &startup, &process)) return false;
    const DWORD wait = WaitForSingleObject(process.hProcess, timeout_ms);
    if (wait != WAIT_OBJECT_0) {
        TerminateProcess(process.hProcess, 2);
        WaitForSingleObject(process.hProcess, 5000);
        CloseHandle(process.hThread);
        CloseHandle(process.hProcess);
        return false;
    }
    DWORD exit_code = 2;
    const bool read_exit = GetExitCodeProcess(process.hProcess, &exit_code) != FALSE;
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return read_exit && exit_code == 0;
}

bool RestoreScenePackBackups(const std::wstring& worker,
                             const std::wstring& engine,
                             const std::wstring& patch_root) {
    if (!IsSupportedWorkerPe(worker)) return false;
    const std::wstring arguments =
        L"--siglus-live-restore --siglus-live-engine " + QuoteArgument(engine) +
        L" --siglus-live-patch-root " + QuoteArgument(patch_root);
    return RunWorkerCommand(worker, arguments, 120000);
}

bool RunSiglusPrelaunch(const std::wstring& worker, const std::wstring& cli,
                        const std::wstring& engine, const std::wstring& cache_root,
                        const std::wstring& patch_root) {
    if (!IsSupportedWorkerPe(worker) || !IsSupportedWorkerPe(cli) ||
        !IsOrdinaryCacheDirectory(cache_root)) return false;
    const std::wstring arguments =
        L"--siglus-live-prelaunch --siglus-live-engine " + QuoteArgument(engine) +
        L" --siglus-live-cli " + QuoteArgument(cli) +
        L" --siglus-cache-root " + QuoteArgument(cache_root) +
        L" --siglus-live-patch-root " + QuoteArgument(patch_root);
    // Prepare every discovered choice before the first selection draw.
    // The worker applies validated option replacements to Scene*.pck using
    // verified backups; the launcher restores the original packages on exit.
    // Keep the wait bounded so a damaged game cannot hold the launcher forever.
    return RunWorkerCommand(worker, arguments, 60UL * 60UL * 1000UL);
}


} // namespace

int wmain(int argc, wchar_t** argv) {
    const bool installed_mode = argc == 1;
    const std::wstring directory = SelfDirectory();
    if (directory.empty()) {
        std::wcerr << L"SIGLUS_LIVE_LAUNCHER_PATH_INVALID\n";
        if (installed_mode) MessageBoxW(nullptr, L"No se pudo localizar la carpeta del juego.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 2;
    }

    std::wstring engine;
    std::wstring worker;
    std::wstring cli;
    std::wstring cache_root;
    std::vector<std::wstring> game_arguments;
    if (installed_mode) {
        if (!ReadInstalledLaunchConfig(directory, engine, worker, cli, cache_root)) {
            std::wcerr << L"SIGLUS_LIVE_INSTALL_RECEIPT_OR_RUNTIME_INVALID\n";
            MessageBoxW(nullptr,
                L"No se pudo verificar la instalación de SIGLUS LIVE.\n\nVuelve al Servidor, pulsa Estado IA Traductora y revisa el diagnóstico. Si hace falta, reinstala el traductor.",
                L"SIGLUS IA", MB_OK | MB_ICONERROR);
            return 2;
        }
    } else {
        if (argc < 2 || !FullPath(argv[1], engine) || !Is32BitPe(engine)) {
            std::wcerr << L"SIGLUS_LIVE_ENGINE_MUST_BE_X86_PE\n";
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
            } else if (std::wcscmp(argv[i], L"--cli") == 0 && i + 1 < argc) {
                if (!FullPath(argv[++i], cli)) return 64;
            } else if (std::wcscmp(argv[i], L"--cache-root") == 0 && i + 1 < argc) {
                if (!FullPath(argv[++i], cache_root)) return 64;
            } else {
                std::wcerr << L"SIGLUS_LIVE_ARGUMENT_INVALID\n";
                return 64;
            }
        }
        if (worker.empty() || cli.empty() || cache_root.empty() ||
            !IsSupportedWorkerPe(worker) || !IsSupportedWorkerPe(cli) ||
            !IsOrdinaryCacheDirectory(cache_root)) {
            std::wcerr << L"SIGLUS_LIVE_WORKER_OR_CACHE_INVALID\n";
            return 2;
        }
    }

    const std::wstring adapter_parent = directory + L"IA Traductora";
    const std::wstring adapter_directory = adapter_parent + L"\\SIGLUS";
    const std::wstring dll_path = adapter_directory + L"\\siglus-live-hook.dll";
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
        std::wcerr << L"SIGLUS_LIVE_HOOK_DLL_MISSING_OR_UNSAFE\n";
        if (installed_mode) MessageBoxW(nullptr,
            L"No se encontró el adaptador SIGLUS LIVE instalado en la carpeta del juego.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 2;
    }

    if (installed_mode) {
        HWND console = GetConsoleWindow();
        if (console) ShowWindow(console, SW_HIDE);
    }

    const std::wstring patch_root =
        adapter_parent + L"\\.local\\SiglusBeta\\scene-patches";
    if (!RestoreScenePackBackups(worker, engine, patch_root)) {
        std::wcerr << L"SIGLUS_LIVE_PCK_RESTORE_FAILED\\n";
        if (installed_mode) MessageBoxW(nullptr,
            L"No se pudieron restaurar las copias originales de las escenas SIGLUS.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 2;
    }
    std::wcout << L"SIGLUS_LIVE_PRELAUNCH_PREPARING_OPTIONS\n" << std::flush;
    if (!RunSiglusPrelaunch(worker, cli, engine, cache_root, patch_root)) {
        const bool restored = RestoreScenePackBackups(worker, engine, patch_root);
        std::wcerr << L"SIGLUS_LIVE_PRELAUNCH_FAILED\n";
        if (!restored) std::wcerr << L"SIGLUS_LIVE_PCK_RESTORE_FAILED\n";
        if (installed_mode) MessageBoxW(nullptr,
            restored
                ? L"No se pudieron preparar todas las opciones con OPUS. El juego no se inició y los recursos originales permanecen intactos."
                : L"Falló la preparación de opciones y la limpieza de una instalación anterior. No abras el juego hasta revisar el diagnóstico.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 2;
    }
    std::wstring command_line = QuoteArgument(engine);
    for (const auto& argument : game_arguments) {
        command_line += L" ";
        command_line += QuoteArgument(argument);
    }
    std::vector<wchar_t> mutable_command(command_line.begin(), command_line.end());
    mutable_command.push_back(L'\0');

    DWORD pck_patched_scenes = 0;
    DWORD pck_patched_strings = 0;
    if (!ReadScenePatchCounters(patch_root, pck_patched_scenes, pck_patched_strings)) {
        RestoreScenePackBackups(worker, engine, patch_root);
        std::wcerr << L"SIGLUS_LIVE_PCK_MANIFEST_INVALID\n";
        if (installed_mode) MessageBoxW(nullptr,
            L"No se pudo verificar el registro de opciones preparadas. El juego no se inició.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 2;
    }
    const std::wstring pck_scenes_value = std::to_wstring(pck_patched_scenes);
    const std::wstring pck_strings_value = std::to_wstring(pck_patched_strings);
    const EnvironmentBackup old_worker = SaveEnvironment(L"IA_SIGLUS_LIVE_WORKER");
    const EnvironmentBackup old_cache = SaveEnvironment(L"IA_SIGLUS_LIVE_CACHE");
    const EnvironmentBackup old_pck_scenes = SaveEnvironment(L"IA_SIGLUS_LIVE_PCK_PATCHED_SCENES");
    const EnvironmentBackup old_pck_strings = SaveEnvironment(L"IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS");
    SetEnvironmentVariableW(L"IA_SIGLUS_LIVE_WORKER", worker.c_str());
    SetEnvironmentVariableW(L"IA_SIGLUS_LIVE_CACHE", cache_root.c_str());
    SetEnvironmentVariableW(L"IA_SIGLUS_LIVE_PCK_PATCHED_SCENES", pck_scenes_value.c_str());
    SetEnvironmentVariableW(L"IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS", pck_strings_value.c_str());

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
    RestoreEnvironment(L"IA_SIGLUS_LIVE_PCK_PATCHED_SCENES", old_pck_scenes);
    RestoreEnvironment(L"IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS", old_pck_strings);

    if (!created) {
        RestoreScenePackBackups(worker, engine, patch_root);
        std::wcerr << L"SIGLUS_LIVE_CREATE_PROCESS_FAILED: "
                   << GetLastError() << L"\n";
        if (installed_mode) MessageBoxW(nullptr,
            L"Windows no pudo iniciar el motor SIGLUS original.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 2;
    }

    wchar_t event_name[96]{};
    swprintf_s(event_name, L"Local\\IA_SIGLUS_LIVE_READY_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE ready = CreateEventW(nullptr, TRUE, FALSE, event_name);
    wchar_t installed_name[96]{};
    swprintf_s(installed_name, L"Local\\IA_SIGLUS_LIVE_INSTALLED_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE installed = CreateEventW(nullptr, TRUE, FALSE, installed_name);
    wchar_t worker_ready_name[96]{};
    swprintf_s(worker_ready_name, L"Local\\IA_SIGLUS_LIVE_WORKER_READY_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE worker_ready = CreateEventW(nullptr, TRUE, FALSE, worker_ready_name);
    wchar_t worker_started_name[96]{};
    swprintf_s(worker_started_name, L"Local\\IA_SIGLUS_LIVE_WORKER_STARTED_%lu",
               static_cast<unsigned long>(process_info.dwProcessId));
    HANDLE worker_started = CreateEventW(nullptr, TRUE, FALSE, worker_started_name);

    std::wcout << L"SIGLUS_LIVE_STARTING_ORIGINAL_GAME\n" << std::flush;

    // Keep the process suspended only until the inherited environment and
    // readiness events exist. Windows must run its loader before Toolhelp can
    // enumerate kernel32.dll in the target process.
    const DWORD resume_count = ResumeThread(process_info.hThread);
    const bool original_thread_resumed =
        resume_count != static_cast<DWORD>(-1);
    const DWORD resume_error =
        original_thread_resumed ? ERROR_SUCCESS : GetLastError();
    const bool injected = original_thread_resumed && InjectProbeDll(
        process_info.hProcess, process_info.dwProcessId, dll_path);

    bool initialized = false;
    if (injected && ready) {
        initialized = WaitForSingleObject(ready, 20000) == WAIT_OBJECT_0;
    }
    const bool hook_installed = initialized && installed &&
        WaitForSingleObject(installed, 0) == WAIT_OBJECT_0;
    const bool worker_started_ok = hook_installed && worker_started &&
        WaitForSingleObject(worker_started, 0) == WAIT_OBJECT_0;
    const bool worker_is_ready = worker_started_ok && worker_ready &&
        WaitForSingleObject(worker_ready, 0) == WAIT_OBJECT_0;

    if (!injected || !hook_installed || !worker_started_ok || !worker_is_ready) {
        if (!original_thread_resumed) {
            std::wcerr << L"SIGLUS_LIVE_ORIGINAL_THREAD_RESUME_FAILED; win32="
                       << resume_error << L"\n";
        } else if (!injected) {
            std::wcerr << L"SIGLUS_LIVE_INJECTION_FAILED\n";
        } else if (!hook_installed) {
            std::wcerr << L"SIGLUS_LIVE_HOOK_NOT_INSTALLED\n";
        }
        else if (!worker_started_ok) std::wcerr << L"SIGLUS_LIVE_WORKER_START_FAILED\n";
        else std::wcerr << L"SIGLUS_LIVE_WORKER_NOT_READY\n";
        if (worker_started) CloseHandle(worker_started);
        if (worker_ready) CloseHandle(worker_ready);
        if (installed) CloseHandle(installed);
        if (ready) CloseHandle(ready);
        TerminateProcess(process_info.hProcess, 2);
        WaitForSingleObject(process_info.hProcess, 5000);
        RestoreScenePackBackups(worker, engine, patch_root);
        CloseHandle(process_info.hThread);
        CloseHandle(process_info.hProcess);
        if (installed_mode) MessageBoxW(nullptr,
            L"SIGLUS LIVE no pudo confirmar el hook y el trabajador OPUS. El juego no se inició para evitar una sesión sin traducción.\n\nAbre el Servidor y copia el diagnóstico de SIGLUS.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 2;
    }

    std::wcout << L"SIGLUS_LIVE_HOOK_INSTALLED\n"
                  L"SIGLUS_LIVE_WORKER_STARTED\n"
                  L"SIGLUS_LIVE_WORKER_READY; private pipe connected and cache snapshot checked.\n"
               << std::flush;

    if (worker_started) CloseHandle(worker_started);
    if (worker_ready) CloseHandle(worker_ready);
    if (installed) CloseHandle(installed);
    if (ready) CloseHandle(ready);
    CloseHandle(process_info.hThread);

    WaitForSingleObject(process_info.hProcess, INFINITE);
    DWORD exit_code = 0;
    GetExitCodeProcess(process_info.hProcess, &exit_code);
    CloseHandle(process_info.hProcess);
    if (!RestoreScenePackBackups(worker, engine, patch_root)) {
        std::wcerr << L"SIGLUS_LIVE_PCK_RESTORE_FAILED\n";
        if (installed_mode) MessageBoxW(nullptr,
            L"El juego se cerró, pero no se pudieron restaurar las escenas originales. No vuelvas a abrirlo hasta revisar el diagnóstico.",
            L"SIGLUS IA", MB_OK | MB_ICONERROR);
        return 3;
    }
    std::wcout << L"SIGLUS_LIVE_PCK_RESTORED\n";
    std::wcout << L"Diagnostic log: " << TempLogPath(process_info.dwProcessId) << L"\n";
    return static_cast<int>(exit_code);
}
