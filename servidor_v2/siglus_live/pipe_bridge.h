#pragma once
#include "signature.h"

#include <windows.h>
#include <bcrypt.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <cwctype>
#include <deque>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace ia::siglus_live {

constexpr std::uint32_t kLivePipeMaxBytes = 16 * 1024;
constexpr std::size_t kLiveQueueCapacity = 2048;
constexpr std::size_t kLiveSnapshotMaxBytes = 128 * 1024 * 1024;

struct LiveRequestHeader { DWORD sequence; DWORD bytes; };
struct LiveResponseHeader { DWORD sequence; DWORD status; DWORD bytes; };
static_assert(sizeof(LiveRequestHeader) == 8, "SIGLUS request ABI changed");
static_assert(sizeof(LiveResponseHeader) == 12, "SIGLUS response ABI changed");

struct LiveRequest {
    DWORD sequence = 0;
    std::wstring source;
    bool priority = false;
};

struct LiveBridgeStats {
    DWORD cache_entries = 0;
    DWORD pending = 0;
    LONG requests = 0;
    LONG translated = 0;
    LONG cache_hits = 0;
    LONG rejected = 0;
    bool connected = false;
};

class LiveBridge {
public:
    bool Start() {
        std::wstring worker, cache;
        if (!ReadEnvironment(L"IA_SIGLUS_LIVE_WORKER", worker) ||
            !ReadEnvironment(L"IA_SIGLUS_LIVE_CACHE", cache)) return false;

        const DWORD worker_attributes = GetFileAttributesW(worker.c_str());
        const DWORD cache_attributes = GetFileAttributesW(cache.c_str());
        if (worker_attributes == INVALID_FILE_ATTRIBUTES ||
            (worker_attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) != 0 ||
            cache_attributes == INVALID_FILE_ATTRIBUTES ||
            (cache_attributes & FILE_ATTRIBUTE_DIRECTORY) == 0 ||
            (cache_attributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0) return false;

        if (!CreateSessionRoot(cache)) return false;

        wchar_t suffix[64]{};
        swprintf_s(suffix, L"IA.SIGLUS.LIVE.%lu",
                   static_cast<unsigned long>(GetCurrentProcessId()));
        pipe_name_ = L"\\\\.\\pipe\\";
        pipe_name_ += suffix;
        pipe_ = CreateNamedPipeW(
            pipe_name_.c_str(),
            PIPE_ACCESS_DUPLEX | FILE_FLAG_FIRST_PIPE_INSTANCE,
            PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS,
            1, 65536, 65536, 0, nullptr);
        if (pipe_ == INVALID_HANDLE_VALUE) return false;

        connected_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        ready_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        if (!connected_ || !ready_) return false;

        HANDLE connector = CreateThread(nullptr, 0, ConnectThread, this, 0, nullptr);
        if (!connector) return false;
        CloseHandle(connector);

        const std::wstring command =
            QuoteArgument(worker) + L" --siglus-live --siglus-live-pipe " +
            QuoteArgument(pipe_name_) + L" --siglus-cache-root " +
            QuoteArgument(cache) + L" --siglus-live-root " +
            QuoteArgument(live_root_) + L" --siglus-live-nonce " + nonce_;
        std::vector<wchar_t> mutable_command(command.begin(), command.end());
        mutable_command.push_back(L'\0');

        STARTUPINFOW startup{};
        startup.cb = sizeof(startup);
        PROCESS_INFORMATION pi{};
        const std::wstring cwd = DirectoryOf(worker);
        if (!CreateProcessW(
                worker.c_str(), mutable_command.data(), nullptr, nullptr, FALSE,
                CREATE_NO_WINDOW, nullptr, cwd.empty() ? nullptr : cwd.c_str(),
                &startup, &pi)) return false;
        worker_process_ = pi.hProcess;
        CloseHandle(pi.hThread);

        enabled_ = true;
        HANDLE io = CreateThread(nullptr, 0, IoThread, this, 0, nullptr);
        if (!io) { enabled_ = false; return false; }
        CloseHandle(io);
        return true;
    }

    bool WaitReady(DWORD timeout_ms) {
        if (!ready_ || WaitForSingleObject(ready_, timeout_ms) != WAIT_OBJECT_0)
            return false;
        return InterlockedCompareExchange(
            const_cast<volatile LONG*>(&pipe_ok_), 0, 0) != 0 &&
            (!worker_process_ || WaitForSingleObject(worker_process_, 0) != WAIT_OBJECT_0);
    }

    bool TryGet(const wchar_t* source, std::size_t length,
                std::wstring& translated) {
        if (!source || length == 0 || length > 2048) return false;
        const std::wstring key(source, length);
        AcquireSRWLockShared(&cache_lock_);
        const auto found = cache_.find(key);
        if (found != cache_.end()) translated = found->second;
        const bool hit = found != cache_.end();
        ReleaseSRWLockShared(&cache_lock_);
        const bool valid = hit && !translated.empty() && translated != key;
        if (valid) InterlockedIncrement(&cache_hits_);
        return valid;
    }

    // Called on the render thread: do not inflate cache-hit diagnostics every frame.
    bool TryGetForRender(const wchar_t* source, std::size_t length,
                         std::wstring& translated) {
        if (!source || length == 0 || length > 2048) return false;
        const std::wstring key(source, length);
        translated.clear();
        AcquireSRWLockShared(&cache_lock_);
        auto found = cache_.find(key);
        if (found != cache_.end()) {
            translated = found->second;
        } else {
            // Some Siglus UI controls pad their labels with edge whitespace.
            // Reuse the canonical cached translation without changing that
            // formatting; interior whitespace remains exact.
            std::size_t left = 0;
            std::size_t right = length;
            while (left < right && std::iswspace(static_cast<wint_t>(source[left])))
                ++left;
            while (right > left && std::iswspace(static_cast<wint_t>(source[right - 1])))
                --right;
            if (left < right && (left != 0 || right != length)) {
                const std::wstring core(source + left, right - left);
                found = cache_.find(core);
                if (found != cache_.end()) {
                    translated.assign(source, left);
                    translated += found->second;
                    translated.append(source + right, length - right);
                }
            }
        }
        const bool hit = !translated.empty() && translated != key;
        ReleaseSRWLockShared(&cache_lock_);
        return hit;
    }

    bool IsKnownTranslation(const wchar_t* text, std::size_t length) {
        if (!text || length == 0 || length > 2048) return false;
        const std::wstring key(text, length);
        AcquireSRWLockShared(&cache_lock_);
        const bool known = translated_values_.find(key) != translated_values_.end();
        ReleaseSRWLockShared(&cache_lock_);
        return known;
    }

    bool MarkRendered(const wchar_t* source, std::size_t length) {
        if (!source || length == 0 || length > 2048) return false;
        const std::wstring key(source, length);
        AcquireSRWLockExclusive(&cache_lock_);
        bool inserted = false;
        if (rendered_.size() < 200000) inserted = rendered_.insert(key).second;
        ReleaseSRWLockExclusive(&cache_lock_);
        return inserted;
    }

    bool Submit(std::uint32_t sequence, TextRole role,
                const wchar_t* source, std::size_t length) {
        if (!enabled_ || !source || length == 0 || length > 2048 ||
            std::find(source, source + length, L'\0') != source + length) return false;
        const std::wstring key(source, length);
        if (key.empty()) return false;

        AcquireSRWLockShared(&cache_lock_);
        const bool cached = cache_.find(key) != cache_.end();
        ReleaseSRWLockShared(&cache_lock_);
        if (cached) return false;

        AcquireSRWLockExclusive(&queue_lock_);
        if (queued_.find(key) != queued_.end()) {
            ReleaseSRWLockExclusive(&queue_lock_);
            return false;
        }
        if (queue_.size() >= kLiveQueueCapacity) {
            InterlockedIncrement(&rejected_);
            ReleaseSRWLockExclusive(&queue_lock_);
            return false;
        }
        // Every text role uses the same FIFO translation queue. Preserve
        // capture order; UI/SELBTN has no separate translation route.
        if (role != TextRole::ui && role != TextRole::line &&
            role != TextRole::name && role != TextRole::backlog) {
            InterlockedIncrement(&rejected_);
            ReleaseSRWLockExclusive(&queue_lock_);
            return false;
        }
        queued_.insert(key);
        queue_.push_back({static_cast<DWORD>(sequence), key, false});
        InterlockedIncrement(&requests_);
        std::stable_sort(queue_.begin(), queue_.end(),
            [](const LiveRequest& a, const LiveRequest& b) {
                if (a.priority != b.priority) return a.priority;
                return a.sequence < b.sequence;
            });
        ReleaseSRWLockExclusive(&queue_lock_);
        WakeAllConditionVariable(&queue_changed_);
        return true;
    }
    // Live choice labels are time-critical: enqueue them ahead of background text.
bool SubmitPriority(std::uint32_t sequence, TextRole role,
                const wchar_t* source, std::size_t length) {
        if (!enabled_ || !source || length == 0 || length > 2048 ||
            std::find(source, source + length, L'\0') != source + length) return false;
        const std::wstring key(source, length);
        if (key.empty()) return false;

        AcquireSRWLockShared(&cache_lock_);
        const bool cached = cache_.find(key) != cache_.end();
        ReleaseSRWLockShared(&cache_lock_);
        if (cached) return false;

        AcquireSRWLockExclusive(&queue_lock_);
        if (queued_.find(key) != queued_.end()) {
            ReleaseSRWLockExclusive(&queue_lock_);
            return false;
        }
        if (queue_.size() >= kLiveQueueCapacity) {
            InterlockedIncrement(&rejected_);
            ReleaseSRWLockExclusive(&queue_lock_);
            return false;
        }
        // Every text role uses the same FIFO translation queue. Preserve
        // capture order; UI/SELBTN has no separate translation route.
        if (role != TextRole::ui && role != TextRole::line &&
            role != TextRole::name && role != TextRole::backlog) {
            InterlockedIncrement(&rejected_);
            ReleaseSRWLockExclusive(&queue_lock_);
            return false;
        }
        queued_.insert(key);
        const auto insert_at = std::find_if(
            queue_.begin(), queue_.end(),
            [](const LiveRequest& request) { return !request.priority; });
        queue_.insert(insert_at, {static_cast<DWORD>(sequence), key, true});
        InterlockedIncrement(&requests_);
        ReleaseSRWLockExclusive(&queue_lock_);
        WakeAllConditionVariable(&queue_changed_);
        return true;
    }


    const std::wstring& LiveRoot() const { return live_root_; }
    const std::wstring& Nonce() const { return nonce_; }

    bool IsPending(const wchar_t* source, std::size_t length) {
        if (!source || length == 0 || length > 2048) return false;
        const std::wstring key(source, length);
        AcquireSRWLockShared(&queue_lock_);
        const bool pending = queued_.find(key) != queued_.end();
        ReleaseSRWLockShared(&queue_lock_);
        return pending;
    }

    LiveBridgeStats GetStats() {
        LiveBridgeStats stats{};
        AcquireSRWLockShared(&cache_lock_);
        stats.cache_entries = static_cast<DWORD>(cache_.size());
        ReleaseSRWLockShared(&cache_lock_);
        AcquireSRWLockShared(&queue_lock_);
        stats.pending = static_cast<DWORD>(queue_.size());
        ReleaseSRWLockShared(&queue_lock_);
        if (InterlockedCompareExchange(&in_flight_, 0, 0) != 0) ++stats.pending;
        stats.requests = InterlockedCompareExchange(&requests_, 0, 0);
        stats.translated = InterlockedCompareExchange(&translated_, 0, 0);
        stats.cache_hits = InterlockedCompareExchange(&cache_hits_, 0, 0);
        stats.rejected = InterlockedCompareExchange(&rejected_, 0, 0);
        stats.connected = InterlockedCompareExchange(&pipe_ok_, 0, 0) != 0;
        return stats;
    }

    void Stop() {
        InterlockedExchange(&stop_, 1);
        if (pipe_ != INVALID_HANDLE_VALUE) CancelIoEx(pipe_, nullptr);
        if (connected_) SetEvent(connected_);
        if (ready_) SetEvent(ready_);
    }

private:
    static bool ReadEnvironment(const wchar_t* name, std::wstring& value) {
        std::vector<wchar_t> buffer(32768);
        const DWORD size = GetEnvironmentVariableW(
            name, buffer.data(), static_cast<DWORD>(buffer.size()));
        if (size == 0 || size >= buffer.size()) return false;
        value.assign(buffer.data(), size);
        return !value.empty();
    }

    bool CreateSessionRoot(const std::wstring& cache) {
        const std::wstring parent = cache + L"\\live";
        if (!CreateDirectoryW(parent.c_str(), nullptr) &&
            GetLastError() != ERROR_ALREADY_EXISTS) return false;
        const DWORD parent_attributes = GetFileAttributesW(parent.c_str());
        if (parent_attributes == INVALID_FILE_ATTRIBUTES ||
            (parent_attributes & FILE_ATTRIBUTE_DIRECTORY) == 0 ||
            (parent_attributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0) return false;

        std::array<unsigned char, 16> random{};
        if (BCryptGenRandom(nullptr, random.data(),
                static_cast<ULONG>(random.size()),
                BCRYPT_USE_SYSTEM_PREFERRED_RNG) != 0) return false;
        static const wchar_t hex[] = L"0123456789abcdef";
        nonce_.clear();
        for (unsigned char byte : random) {
            nonce_ += hex[(byte >> 4) & 0x0f];
            nonce_ += hex[byte & 0x0f];
        }
        live_root_ = parent + L"\\" + nonce_;
        if (!CreateDirectoryW(live_root_.c_str(), nullptr)) return false;
        const DWORD root_attributes = GetFileAttributesW(live_root_.c_str());
        return root_attributes != INVALID_FILE_ATTRIBUTES &&
            (root_attributes & FILE_ATTRIBUTE_DIRECTORY) != 0 &&
            (root_attributes & FILE_ATTRIBUTE_REPARSE_POINT) == 0;
    }

    static std::wstring QuoteArgument(const std::wstring& value) {
        if (value.empty()) return L"\"\"";
        if (value.find_first_of(L" \t\n\v\"") == std::wstring::npos) return value;
        std::wstring q = L"\"";
        std::size_t slashes = 0;
        for (wchar_t c : value) {
            if (c == L'\\') ++slashes;
            else if (c == L'"') {
                q.append(slashes * 2 + 1, L'\\');
                q += L'"';
                slashes = 0;
            } else {
                q.append(slashes, L'\\');
                slashes = 0;
                q += c;
            }
        }
        q.append(slashes * 2, L'\\');
        q += L'"';
        return q;
    }

    static std::wstring DirectoryOf(const std::wstring& path) {
        const auto p = path.find_last_of(L"\\/");
        return p == std::wstring::npos ? std::wstring{} : path.substr(0, p);
    }

    static DWORD WINAPI ConnectThread(void* context) {
        auto* self = static_cast<LiveBridge*>(context);
        const BOOL ok = ConnectNamedPipe(self->pipe_, nullptr);
        if (!ok && GetLastError() != ERROR_PIPE_CONNECTED) {
            InterlockedExchange(&self->pipe_ok_, 0);
            SetEvent(self->ready_);
        } else {
            InterlockedExchange(&self->pipe_ok_, 1);
        }
        SetEvent(self->connected_);
        return 0;
    }

    static DWORD WINAPI IoThread(void* context) {
        return static_cast<LiveBridge*>(context)->RunIo();
    }

    DWORD RunIo() {
        while (InterlockedCompareExchange(&stop_, 0, 0) == 0) {
            const DWORD connection = WaitForSingleObject(connected_, 100);
            if (connection != WAIT_OBJECT_0) {
                if (worker_process_ &&
                    WaitForSingleObject(worker_process_, 0) == WAIT_OBJECT_0) {
                    InterlockedExchange(&pipe_ok_, 0);
                    SetEvent(ready_);
                    break;
                }
                continue;
            }
            if (InterlockedCompareExchange(&pipe_ok_, 0, 0) == 0) break;
            if (!snapshot_loaded_) {
                LoadSnapshot();
                snapshot_loaded_ = true;
                last_snapshot_poll_ = GetTickCount64();
                SetEvent(ready_);
            } else if (GetTickCount64() - last_snapshot_poll_ >= 500) {
                // The sidecar atomically refreshes this snapshot while it
                // pretranslates later scenes. Merge only when the file changed.
                last_snapshot_poll_ = GetTickCount64();
                LoadSnapshot();
            }

            LiveRequest request;
            if (!Pop(request)) {
                Sleep(10);
                continue;
            }

            std::string utf8;
            if (!WideToUtf8(request.source, utf8) ||
                utf8.empty() || utf8.size() > kLivePipeMaxBytes) {
                InterlockedIncrement(&rejected_);
                FinishRequest(request.source);
                continue;
            }
            const LiveRequestHeader header{
                request.sequence, static_cast<DWORD>(utf8.size())
            };
            bool ok = WriteAll(&header, sizeof(header)) &&
                WriteAll(utf8.data(), static_cast<DWORD>(utf8.size()));

            LiveResponseHeader response{};
            if (ok) ok = WaitForBytes(sizeof(response), GetTickCount64() + 30000) &&
                ReadAll(&response, sizeof(response)) &&
                response.bytes <= kLivePipeMaxBytes;

            std::vector<char> payload;
            if (ok && response.bytes) {
                payload.resize(response.bytes);
                ok = WaitForBytes(response.bytes, GetTickCount64() + 30000) &&
                    ReadAll(payload.data(), response.bytes);
            }

            bool accepted = false;
            if (ok && response.sequence == request.sequence &&
                response.status == 0 && !payload.empty()) {
                std::wstring translated;
                if (Utf8ToWide(payload.data(), payload.size(), translated) &&
                    !translated.empty() && translated != request.source &&
                    translated.size() <= 2048) {
                    AcquireSRWLockExclusive(&cache_lock_);
                    if (cache_.size() < 200000) {
                        const auto inserted = cache_.emplace(request.source, translated);
                        if (inserted.second) translated_values_.insert(translated);
                        accepted = inserted.second;
                    }
                    ReleaseSRWLockExclusive(&cache_lock_);
                }
            }
            if (accepted) InterlockedIncrement(&translated_);
            else InterlockedIncrement(&rejected_);
            FinishRequest(request.source);
            if (!ok) {
                InterlockedExchange(&pipe_ok_, 0);
                break;
            }
        }
        return 0;
    }

    bool Pop(LiveRequest& request) {
        AcquireSRWLockExclusive(&queue_lock_);
        if (queue_.empty()) {
            ReleaseSRWLockExclusive(&queue_lock_);
            return false;
        }
        request = std::move(queue_.front());
        queue_.pop_front();
        InterlockedExchange(&in_flight_, 1);
        ReleaseSRWLockExclusive(&queue_lock_);
        return true;
    }

    void FinishRequest(const std::wstring& source) {
        AcquireSRWLockExclusive(&queue_lock_);
        queued_.erase(source);
        InterlockedExchange(&in_flight_, 0);
        ReleaseSRWLockExclusive(&queue_lock_);
    }

    void LoadSnapshot() {
        const std::wstring path = live_root_ + L"\\warm-cache.bin";
        WIN32_FILE_ATTRIBUTE_DATA attributes{};
        if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &attributes))
            return;
        const ULONGLONG attribute_size =
            (static_cast<ULONGLONG>(attributes.nFileSizeHigh) << 32) |
            attributes.nFileSizeLow;
        if (attribute_size < 44 ||
            attribute_size > static_cast<ULONGLONG>(kLiveSnapshotMaxBytes)) return;
        if (snapshot_size_ == attribute_size &&
            CompareFileTime(&snapshot_write_time_, &attributes.ftLastWriteTime) == 0)
            return;

        HANDLE file = CreateFileW(path.c_str(), GENERIC_READ,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) return;
        LARGE_INTEGER size{};
        BY_HANDLE_FILE_INFORMATION file_info{};
        const bool info_ok = GetFileInformationByHandle(file, &file_info) != FALSE;
        if (!info_ok || !GetFileSizeEx(file, &size) || size.QuadPart < 44 ||
            size.QuadPart > static_cast<LONGLONG>(kLiveSnapshotMaxBytes)) {
            CloseHandle(file);
            return;
        }
        std::vector<std::uint8_t> raw(static_cast<std::size_t>(size.QuadPart));
        DWORD read = 0;
        const bool ok = ReadFile(file, raw.data(),
            static_cast<DWORD>(raw.size()), &read, nullptr) != FALSE &&
            read == raw.size();
        CloseHandle(file);
        std::string nonce_ascii;
        nonce_ascii.reserve(nonce_.size());
        for (wchar_t character : nonce_) {
            if (character > 0x7f) return;
            nonce_ascii.push_back(static_cast<char>(character));
        }
        if (!ok || nonce_ascii.size() != 32 ||
            std::memcmp(raw.data(), "SIGLWC01", 8) != 0 ||
            std::memcmp(raw.data() + 8, nonce_ascii.data(), 32) != 0) return;

        const DWORD count = ReadU32(raw.data() + 40);
        if (count > 200000) return;
        std::size_t offset = 44;
        std::unordered_map<std::wstring, std::wstring> loaded;
        loaded.reserve(count);
        for (DWORD i = 0; i < count; ++i) {
            if (offset + 8 > raw.size()) return;
            const DWORD source_bytes = ReadU32(raw.data() + offset);
            const DWORD target_bytes = ReadU32(raw.data() + offset + 4);
            offset += 8;
            if (source_bytes == 0 || target_bytes == 0 ||
                source_bytes > kLivePipeMaxBytes || target_bytes > kLivePipeMaxBytes ||
                offset + source_bytes + target_bytes > raw.size()) return;
            std::wstring source, translated;
            if (!Utf8ToWide(reinterpret_cast<const char*>(raw.data() + offset),
                            source_bytes, source)) return;
            offset += source_bytes;
            if (!Utf8ToWide(reinterpret_cast<const char*>(raw.data() + offset),
                            target_bytes, translated)) return;
            offset += target_bytes;
            if (!source.empty() && !translated.empty() && source != translated)
                loaded.emplace(std::move(source), std::move(translated));
        }
        if (offset != raw.size()) return;
        AcquireSRWLockExclusive(&cache_lock_);
        for (const auto& item : loaded) {
            if (cache_.size() >= 200000) break;
            const auto inserted = cache_.emplace(item.first, item.second);
            if (inserted.second) {
                translated_values_.insert(item.second);
                InterlockedIncrement(&translated_);
            }
        }
        ReleaseSRWLockExclusive(&cache_lock_);
        snapshot_size_ = static_cast<ULONGLONG>(size.QuadPart);
        snapshot_write_time_ = file_info.ftLastWriteTime;
    }

    static DWORD ReadU32(const std::uint8_t* p) {
        return static_cast<DWORD>(p[0]) |
            (static_cast<DWORD>(p[1]) << 8) |
            (static_cast<DWORD>(p[2]) << 16) |
            (static_cast<DWORD>(p[3]) << 24);
    }

    bool WideToUtf8(const std::wstring& source, std::string& output) const {
        const int needed = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS,
            source.data(), static_cast<int>(source.size()), nullptr, 0, nullptr, nullptr);
        if (needed <= 0 || needed > static_cast<int>(kLivePipeMaxBytes)) return false;
        output.resize(static_cast<std::size_t>(needed));
        return WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS,
            source.data(), static_cast<int>(source.size()), output.data(),
            needed, nullptr, nullptr) == needed;
    }

    bool Utf8ToWide(const char* source, std::size_t size, std::wstring& output) const {
        if (!source || size == 0 || size > kLivePipeMaxBytes) return false;
        const int needed = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
            source, static_cast<int>(size), nullptr, 0);
        if (needed <= 0 || needed > 2048) return false;
        output.resize(static_cast<std::size_t>(needed));
        return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
            source, static_cast<int>(size), output.data(), needed) == needed;
    }

    bool WriteAll(const void* data, DWORD size) {
        const auto* cursor = static_cast<const std::uint8_t*>(data);
        DWORD remaining = size;
        while (remaining) {
            DWORD written = 0;
            if (!WriteFile(pipe_, cursor, remaining, &written, nullptr) || written == 0)
                return false;
            cursor += written;
            remaining -= written;
        }
        return true;
    }

    bool ReadAll(void* data, DWORD size) {
        auto* cursor = static_cast<std::uint8_t*>(data);
        DWORD remaining = size;
        while (remaining) {
            DWORD received = 0;
            if (!ReadFile(pipe_, cursor, remaining, &received, nullptr) || received == 0)
                return false;
            cursor += received;
            remaining -= received;
        }
        return true;
    }

    bool WaitForBytes(DWORD required, ULONGLONG deadline) const {
        for (;;) {
            DWORD available = 0;
            if (!PeekNamedPipe(pipe_, nullptr, 0, nullptr, &available, nullptr))
                return false;
            if (available >= required) return true;
            if (GetTickCount64() >= deadline ||
                InterlockedCompareExchange(const_cast<volatile LONG*>(&stop_), 0, 0) != 0) return false;
            if (worker_process_ &&
                WaitForSingleObject(worker_process_, 0) == WAIT_OBJECT_0) return false;
            Sleep(5);
        }
    }

    std::wstring pipe_name_;
    std::wstring live_root_;
    std::wstring nonce_;
    HANDLE pipe_ = INVALID_HANDLE_VALUE;
    HANDLE connected_ = nullptr;
    HANDLE ready_ = nullptr;
    HANDLE worker_process_ = nullptr;
    SRWLOCK queue_lock_ = SRWLOCK_INIT;
    SRWLOCK cache_lock_ = SRWLOCK_INIT;
    CONDITION_VARIABLE queue_changed_ = CONDITION_VARIABLE_INIT;
    std::deque<LiveRequest> queue_;
    std::unordered_set<std::wstring> queued_;
    std::unordered_map<std::wstring, std::wstring> cache_;
    std::unordered_set<std::wstring> translated_values_;
    std::unordered_set<std::wstring> rendered_;
    volatile LONG pipe_ok_ = 0;
    volatile LONG stop_ = 0;
    volatile LONG requests_ = 0;
    volatile LONG translated_ = 0;
    volatile LONG cache_hits_ = 0;
    volatile LONG rejected_ = 0;
    volatile LONG in_flight_ = 0;
    bool enabled_ = false;
    bool snapshot_loaded_ = false;
    ULONGLONG snapshot_size_ = 0;
    ULONGLONG last_snapshot_poll_ = 0;
    FILETIME snapshot_write_time_{};
};

} // namespace ia::siglus_live
