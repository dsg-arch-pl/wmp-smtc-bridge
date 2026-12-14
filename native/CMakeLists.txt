cmake_minimum_required(VERSION 3.20)
project(wmp_smtc_bridge_native LANGUAGES CXX)

# C++20: C++/WinRT then uses the standard <coroutine>. In C++17 mode it falls back to <experimental/coroutine>,
# which recent MSVC versions reject outright (error STL1011).
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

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
  # the resource script gets the absolute path of the icon, so it builds the same with Visual Studio and Ninja
  get_filename_component(WMPB_ICON_PATH "${CMAKE_CURRENT_SOURCE_DIR}/../assets/icon.ico" ABSOLUTE)
  configure_file(src/app.rc.in "${CMAKE_CURRENT_BINARY_DIR}/app.rc" @ONLY)

  add_executable(wmp-smtc-bridge WIN32
    src/main.cpp
    src/common.cpp
    src/players.cpp
    src/winamp.cpp
    src/openfiles.cpp
    src/audio.cpp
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
    "${CMAKE_CURRENT_BINARY_DIR}/app.rc")
  target_link_libraries(wmp-smtc-bridge PRIVATE wmpb_util windowsapp shell32 ole32 oleaut32 user32 advapi32 shlwapi winhttp)
  target_compile_definitions(wmp-smtc-bridge PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN NOMINMAX
    _SILENCE_EXPERIMENTAL_COROUTINE_DEPRECATION_WARNINGS)  # safety net should a header still ask for the old one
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
