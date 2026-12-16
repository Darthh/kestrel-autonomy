# Quality builds, all off by default. Included at the end of the top-level CMakeLists.txt.
#   -DKESTREL_SANITIZE="address;undefined"   sanitizers (GCC/Clang)
#   -DKESTREL_COVERAGE=ON                      gcov instrumentation (GCC/Clang)
#   -DKESTREL_FUZZ=ON                          libFuzzer targets (Clang)

set(KESTREL_SANITIZE "" CACHE STRING "Sanitizers to build with, e.g. address;undefined")
option(KESTREL_COVERAGE "Build with coverage instrumentation" OFF)
option(KESTREL_FUZZ "Build the libFuzzer targets" OFF)

# kestrel_bench is left out: it replaces operator new to count allocations.
set(KESTREL_QUALITY_TARGETS kestrel kestrel_device kestrel_sim kestrel_swarm kestrel_replay kestrel_hil_feed kestrel_logdiff
    kestrel_firmware_host kestrel_tests)

# Instrumented builds skip kestrel_bench: it would link the instrumented library without the
# runtime, and timings under ASan or gcov mean nothing.
if((KESTREL_SANITIZE OR KESTREL_COVERAGE) AND TARGET kestrel_bench)
  set_target_properties(kestrel_bench PROPERTIES EXCLUDE_FROM_ALL ON)
endif()

if(KESTREL_SANITIZE)
  if(MSVC)
    message(FATAL_ERROR "KESTREL_SANITIZE needs GCC or Clang")
  endif()
  list(JOIN KESTREL_SANITIZE "," kestrel_sanitizers)
  foreach(target ${KESTREL_QUALITY_TARGETS})
    if(TARGET ${target})
      target_compile_options(${target} PRIVATE -fsanitize=${kestrel_sanitizers} -fno-omit-frame-pointer -fno-sanitize-recover=all)
      target_link_options(${target} PRIVATE -fsanitize=${kestrel_sanitizers})
    endif()
  endforeach()
endif()

if(KESTREL_COVERAGE)
  if(MSVC)
    message(FATAL_ERROR "KESTREL_COVERAGE needs GCC or Clang")
  endif()
  foreach(target ${KESTREL_QUALITY_TARGETS})
    if(TARGET ${target})
      # -O0 makes Eigen-heavy runs crawl. Atomic counters: kestrel_sim --threads runs seeds in
      # parallel, and racing plain counters give gcovr negative hit counts.
      target_compile_options(${target} PRIVATE --coverage -O1 -fprofile-update=atomic)
      target_link_options(${target} PRIVATE --coverage)
    endif()
  endforeach()
endif()

if(KESTREL_FUZZ)
  if(NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    message(FATAL_ERROR "KESTREL_FUZZ needs Clang (libFuzzer)")
  endif()
  set(kestrel_fuzz_flags -fsanitize=fuzzer-no-link,address,undefined -fno-sanitize-recover=all)
  target_compile_options(kestrel PRIVATE ${kestrel_fuzz_flags})
  target_compile_options(kestrel_device PRIVATE ${kestrel_fuzz_flags})
  foreach(name fuzz_scenario fuzz_device)
    add_executable(${name} fuzz/${name}.cpp)
    target_link_libraries(${name} PRIVATE kestrel_device)
    target_compile_options(${name} PRIVATE -fsanitize=fuzzer,address,undefined -fno-sanitize-recover=all)
    target_link_options(${name} PRIVATE -fsanitize=fuzzer,address,undefined)
  endforeach()
endif()
