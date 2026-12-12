cmake_minimum_required(VERSION 3.21)
project(siglus_live_ra01 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

include(FetchContent)
FetchContent_Declare(
    minhook
    GIT_REPOSITORY https://github.com/TsudaKageyu/minhook.git
    GIT_TAG c3fcafdc10146beb5919319d0683e44e3c30d537
    GIT_SHALLOW FALSE
)
FetchContent_MakeAvailable(minhook)

enable_testing()

# F10 diagnostics are exercised independently from the live game process.

add_library(siglus-live-hook SHARED siglus_live_hook.cpp)
target_include_directories(siglus-live-hook PRIVATE .)
target_link_libraries(siglus-live-hook PRIVATE minhook bcrypt)
target_compile_definitions(siglus-live-hook PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)
set_target_properties(siglus-live-hook PROPERTIES OUTPUT_NAME "siglus-live-hook")

add_executable(siglus-live-probe siglus_live_launcher.cpp)
target_compile_definitions(siglus-live-probe PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)
target_link_libraries(siglus-live-probe PRIVATE bcrypt)
set_target_properties(siglus-live-probe PROPERTIES OUTPUT_NAME "SIGLUS-LIVE-PROBE")

add_executable(siglus-live-signature-test signature_test.cpp)
target_include_directories(siglus-live-signature-test PRIVATE .)
add_test(NAME siglus-live-signature-test COMMAND siglus-live-signature-test)

add_executable(siglus-live-module-wait-test module_wait_test.cpp)
target_compile_definitions(siglus-live-module-wait-test PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)
add_test(NAME siglus-live-module-wait-test COMMAND siglus-live-module-wait-test)

add_executable(siglus-live-panel-test panel_test.cpp)
target_include_directories(siglus-live-panel-test PRIVATE .)
target_compile_definitions(siglus-live-panel-test PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)
target_link_libraries(siglus-live-panel-test PRIVATE user32)
add_test(NAME siglus-live-panel-test COMMAND siglus-live-panel-test)

add_executable(siglus-live-text-filter-test text_filter_test.cpp)
target_include_directories(siglus-live-text-filter-test PRIVATE .)
add_test(NAME siglus-live-text-filter-test COMMAND siglus-live-text-filter-test)

add_executable(siglus-live-translation-wait-test translation_wait_test.cpp)
target_include_directories(siglus-live-translation-wait-test PRIVATE .)
target_compile_definitions(siglus-live-translation-wait-test PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)
target_link_libraries(siglus-live-translation-wait-test PRIVATE user32)
add_test(NAME siglus-live-translation-wait-test COMMAND siglus-live-translation-wait-test)

add_executable(siglus-live-text-object-layout-test text_object_layout_test.cpp)
target_include_directories(siglus-live-text-object-layout-test PRIVATE .)
add_test(NAME siglus-live-text-object-layout-test COMMAND siglus-live-text-object-layout-test)

if(MSVC)
    foreach(target IN ITEMS
        siglus-live-hook
        siglus-live-probe
        siglus-live-signature-test
        siglus-live-module-wait-test
        siglus-live-panel-test
        siglus-live-text-filter-test
        siglus-live-translation-wait-test
        siglus-live-text-object-layout-test
    )
        target_compile_options(${target} PRIVATE /utf-8)
    endforeach()
endif()
