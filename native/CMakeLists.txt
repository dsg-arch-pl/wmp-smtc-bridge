cmake_minimum_required(VERSION 3.20)
project(wmp_smtc_bridge_native LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(WMPB_FINAL "Release build: no '-native' suffix on the data folder, mutexes and shortcuts" OFF)

if(MSVC)
  # static C runtime: nothing to install next to the exe; small optimised code
  set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded")
  set(CMAKE_CXX_FLAGS_RELEASE "/O1 /Gy /GL /DNDEBUG")
  set(CMAKE_EXE_LINKER_FLAGS_RELEASE "/LTCG /OPT:REF /OPT:ICF")
endif()

# ---- the pure helpers, with their tests (run on any platform)
add_library(wmpb_util STATIC src/util.cpp src/selector.cpp src/titles.cpp src/playerdefs.cpp)
target_include_directories(wmpb_util PUBLIC src)
add_executable(util_tests tests/test_util.cpp)
target_link_libraries(util_tests PRIVATE wmpb_util)
enable_testing()
add_test(NAME util_tests COMMAND util_tests)

# ---- the program (Windows only)
if(WIN32)
  add_executable(wmp-smtc-bridge WIN32
    src/main.cpp
    src/common.cpp
    src/players.cpp
    src/winamp.cpp
    src/openfiles.cpp
    src/generic.cpp
    src/wmp.cpp
    src/driver.cpp
    src/update.cpp
    src/status.cpp
    src/media.cpp
    src/bridge.cpp
    src/shortcuts.cpp
    src/install.cpp
    src/watcher.cpp
    src/app.rc)
  target_link_libraries(wmp-smtc-bridge PRIVATE wmpb_util windowsapp shell32 ole32 oleaut32 user32 advapi32 shlwapi winhttp)
  target_compile_definitions(wmp-smtc-bridge PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN NOMINMAX)
  if(WMPB_FINAL)
    target_compile_definitions(wmp-smtc-bridge PRIVATE WMPB_FINAL)
  endif()
  if(MSVC)
    target_compile_options(wmp-smtc-bridge PRIVATE /W4 /permissive- /utf-8 /EHsc /Zc:__cplusplus)
  endif()

  # C++/WinRT headers ship with the Windows SDK (<sdk>\Include\<version>\cppwinrt); Visual Studio
  # puts them on the include path, this only covers plain command-line setups.
  if(DEFINED ENV{WindowsSdkDir} AND DEFINED ENV{WindowsSDKVersion})
    file(TO_CMAKE_PATH "$ENV{WindowsSdkDir}" _sdk_dir)
    string(REGEX REPLACE "[\\\\/]$" "" _sdk_ver "$ENV{WindowsSDKVersion}")
    if(EXISTS "${_sdk_dir}/Include/${_sdk_ver}/cppwinrt")
      target_include_directories(wmp-smtc-bridge SYSTEM PRIVATE "${_sdk_dir}/Include/${_sdk_ver}/cppwinrt")
    endif()
  endif()
endif()
