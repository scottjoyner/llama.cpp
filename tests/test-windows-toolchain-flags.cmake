# Hermetic regression check for the Windows LLVM toolchain files.
#
# Hosted windows-2025 images pair the MSVC 14.52 STL (which needs Clang 22)
# with Clang 20, so both Windows LLVM toolchains must set the documented
# compiler/STL compatibility opt-out in CMAKE_CXX_FLAGS_INIT.
#
# This only reads CMake files: no compiler, network, or build tree is needed.
# Run with: cmake -P tests/test-windows-toolchain-flags.cmake

set(REQUIRED_FLAG "-D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH")
get_filename_component(REPO_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)

function(check_toolchain_flags TOOLCHAIN)
    # Each call gets a fresh scope so the previous toolchain cannot leak in.
    unset(CMAKE_CXX_FLAGS_INIT)
    include("${REPO_ROOT}/cmake/${TOOLCHAIN}")

    string(FIND "${CMAKE_CXX_FLAGS_INIT}" "${REQUIRED_FLAG}" flag_pos)
    if(flag_pos EQUAL -1)
        message(FATAL_ERROR
            "${TOOLCHAIN}: CMAKE_CXX_FLAGS_INIT is missing ${REQUIRED_FLAG} "
            "(got: '${CMAKE_CXX_FLAGS_INIT}')")
    endif()
    message(STATUS "OK: ${TOOLCHAIN} sets ${REQUIRED_FLAG}")
endfunction()

check_toolchain_flags("arm64-windows-llvm.cmake")
check_toolchain_flags("x64-windows-llvm.cmake")
