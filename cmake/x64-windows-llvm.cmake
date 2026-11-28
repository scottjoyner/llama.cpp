set( CMAKE_SYSTEM_NAME Windows )
set( CMAKE_SYSTEM_PROCESSOR x86_64 )

set( CMAKE_C_COMPILER    clang )
set( CMAKE_CXX_COMPILER  clang++ )

# MSVC 14.52 STL requires Clang 22; hosted runners still ship Clang 20.
set( CMAKE_CXX_FLAGS_INIT "-D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH" )
