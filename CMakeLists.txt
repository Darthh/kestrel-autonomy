cmake_minimum_required(VERSION 3.20)
project(kestrel VERSION 1.1.0 LANGUAGES CXX)

# Scenario parsing reports errors with exceptions; WebAssembly needs them switched on.
if(EMSCRIPTEN)
  add_compile_options(-fwasm-exceptions)
  add_link_options(-fwasm-exceptions)
  # Vector instructions and optimising across files: together about a quarter faster in the browser.
  add_compile_options(-msimd128 -flto)
  add_link_options(-msimd128 -flto)
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

option(KESTREL_BUILD_TESTS "Build the GoogleTest unit tests" ON)

include(FetchContent)

# Eigen is header-only: use a system install if there is one, otherwise fetch the
# headers without running Eigen's own CMake project.
find_package(Eigen3 3.4 QUIET NO_MODULE)
if(NOT TARGET Eigen3::Eigen)
  FetchContent_Declare(eigen
    URL https://gitlab.com/libeigen/eigen/-/archive/3.4.0/eigen-3.4.0.tar.gz
    URL_HASH SHA256=8586084f71f9bde545ee7fa6d00288b264a2b7ac3607b974e54d13e7162c1c72
    SOURCE_SUBDIR headers-only)
  FetchContent_MakeAvailable(eigen)
  add_library(Eigen3::Eigen INTERFACE IMPORTED)
  target_include_directories(Eigen3::Eigen INTERFACE ${eigen_SOURCE_DIR})
endif()

add_library(kestrel
  src/core/config.cpp
  src/core/sha256.cpp
  src/world/buildings.cpp
  src/world/city.cpp
  src/world/platform.cpp
  src/world/scene.cpp
  src/world/ship.cpp
  src/world/terrain.cpp
  src/vehicle/aero.cpp
  src/vehicle/fdi.cpp
  src/vehicle/propeller.cpp
  src/vehicle/rollout.cpp
  src/vehicle/rotor.cpp
  src/vehicle/trainer.cpp
  src/vehicle/vehicle.cpp
  src/sensors/camera_flight.cpp
  src/sensors/fmcw.cpp
  src/sensors/sensor_faults.cpp
  src/sensors/sensor_models.cpp
  src/sensors/sensor_recorder.cpp
  src/navigation/gnss.cpp
  src/navigation/integrity.cpp
  src/navigation/jamming.cpp
  src/navigation/lidar_odometry.cpp
  src/navigation/mapnav.cpp
  src/navigation/nav.cpp
  src/navigation/nav_filter.cpp
  src/navigation/rio.cpp
  src/navigation/slam.cpp
  src/navigation/visual_odometry.cpp
  src/navigation/yaw_estimator.cpp
  src/perception/emitters.cpp
  src/perception/imm.cpp
  src/perception/overhead.cpp
  src/perception/perception.cpp
  src/perception/tracking.cpp
  src/planning/landing_spot.cpp
  src/planning/landing_target.cpp
  src/planning/obstacle_map.cpp
  src/planning/planner.cpp
  src/planning/route3d.cpp
  src/planning/trajectory.cpp
  src/mission/bt.cpp
  src/mission/commander.cpp
  src/mission/mission.cpp
  src/mission/pilot.cpp
  src/mission/safety.cpp
  src/mission/skills.cpp
  src/swarm/avoidance.cpp
  src/swarm/daa.cpp
  src/swarm/formation.cpp
  src/swarm/swarm.cpp
  src/swarm/utm.cpp
  src/comms/companion.cpp
  src/comms/dis.cpp
  src/comms/link_budget.cpp
  src/comms/mavlink.cpp
  src/comms/telemetry_log.cpp
  src/simulation/live.cpp
  src/simulation/scenario.cpp
  src/simulation/scoring.cpp
  src/simulation/simulation.cpp
  src/simulation/study.cpp
  src/pages/nav_flight.cpp
  src/pages/patrol.cpp
  src/pages/rescue_picture.cpp
  src/pages/sortie.cpp)
target_include_directories(kestrel PUBLIC include)
# Where map_source = atlas:<site> finds the ground station's field maps. For this file only: a path in every
# command would keep ccache from sharing objects between two checkouts, as CI's regression report has.
set_source_files_properties(src/navigation/mapnav.cpp PROPERTIES COMPILE_DEFINITIONS
  "KESTREL_ATLAS_DIR=\"${CMAKE_CURRENT_SOURCE_DIR}/dashboard/live/assets/atlas\"")
# These go through every pixel of every frame. Without optimization a flight on camera frames takes ten minutes, and
# the coverage job gives it four.
if(NOT MSVC)
  set_source_files_properties(src/sensors/camera_flight.cpp src/navigation/visual_odometry.cpp PROPERTIES COMPILE_OPTIONS "$<$<CONFIG:Debug>:-O2>")
endif()
target_link_libraries(kestrel PUBLIC Eigen3::Eigen)
if(MSVC)
  target_compile_options(kestrel PRIVATE /W4 /permissive- /utf-8)
else()
  target_compile_options(kestrel PRIVATE -Wall -Wextra -Wpedantic -Wshadow)
endif()

# Single-config generators put binaries in build/; keep MSVC the same.
# Hardware-in-the-loop: the device firmware built for the desktop, and the stream generator.
add_library(kestrel_device firmware/device.cpp)
target_link_libraries(kestrel_device PUBLIC kestrel)
target_include_directories(kestrel_device PUBLIC firmware)
add_executable(kestrel_firmware_host firmware/main_host.cpp)
target_link_libraries(kestrel_firmware_host PRIVATE kestrel_device)

foreach(app kestrel_sim kestrel_swarm kestrel_study kestrel_utm kestrel_replay kestrel_bench kestrel_hil_feed kestrel_logdiff kestrel_mavlink kestrel_pilot kestrel_dis)
  add_executable(${app} apps/${app}.cpp)
  target_link_libraries(${app} PRIVATE kestrel kestrel_device)
  set_target_properties(${app} PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}
    RUNTIME_OUTPUT_DIRECTORY_RELEASE ${CMAKE_BINARY_DIR}
    RUNTIME_OUTPUT_DIRECTORY_DEBUG ${CMAKE_BINARY_DIR}/debug)
endforeach()
find_package(Threads REQUIRED)  # kestrel_sim --seeds and kestrel_study fly on a thread pool
# The software city camera, for Python and the tests; the simulator itself does not need it.
add_library(kestrel_render STATIC src/world/render.cpp)
target_link_libraries(kestrel_render PUBLIC kestrel Threads::Threads)
target_link_libraries(kestrel_sim PRIVATE Threads::Threads ${CMAKE_DL_LIBS})  # --plugin
target_link_libraries(kestrel_study PRIVATE Threads::Threads)
if(WIN32)
  target_link_libraries(kestrel_mavlink PRIVATE ws2_32)
  target_link_libraries(kestrel_dis PRIVATE ws2_32)
  target_link_libraries(kestrel_pilot PRIVATE ws2_32)
endif()
set_target_properties(kestrel_firmware_host PROPERTIES
  RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}
  RUNTIME_OUTPUT_DIRECTORY_RELEASE ${CMAKE_BINARY_DIR}
  RUNTIME_OUTPUT_DIRECTORY_DEBUG ${CMAKE_BINARY_DIR}/debug)

if(KESTREL_BUILD_TESTS)
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.17.0.tar.gz
    URL_HASH SHA256=65fab701d9829d38cb77c14acdc431d2108bfdbf8979e40eb8ae567edf10b27c)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)

  enable_testing()
  add_executable(kestrel_tests
    tests/test_avoidance.cpp
    tests/test_bt.cpp
    tests/test_buildings.cpp
    tests/test_camera_flight.cpp
    tests/test_city.cpp
    tests/test_follow.cpp
    tests/test_route3d.cpp
    tests/test_obstacle_map.cpp
    tests/test_lidar_odometry.cpp
    tests/test_jamming.cpp
    tests/test_render.cpp
    tests/test_commander.cpp
    tests/test_companion.cpp
    tests/test_config.cpp
    tests/test_daa.cpp
    tests/test_emitters.cpp
    tests/test_fmcw.cpp
    tests/test_formation.cpp
    tests/test_dis.cpp
    tests/test_fdi.cpp
    tests/test_imm.cpp
    tests/test_integrity.cpp
    tests/test_gnss.cpp
    tests/test_live.cpp
    tests/test_mapnav.cpp
    tests/test_nav_flight.cpp
    tests/test_mavlink.cpp
    tests/test_nav.cpp
    tests/test_next_gen.cpp
    tests/test_patrol.cpp
    tests/test_payload.cpp
    tests/test_perception.cpp
    tests/test_planner.cpp
    tests/test_platform.cpp
    tests/test_plugin.cpp
    tests/test_rescue_picture.cpp
    tests/test_rotor.cpp
    tests/test_rollout.cpp
    tests/test_precision.cpp
    tests/test_safety.cpp
    tests/test_landing_spot.cpp
    tests/test_landing_target.cpp
    tests/test_scoring.cpp
    tests/test_sensor_faults.cpp
    tests/test_sensor_models.cpp
    tests/test_sensor_recorder.cpp
    tests/test_ship.cpp
    tests/test_simulation.cpp
    tests/test_slam.cpp
    tests/test_skills.cpp
    tests/test_sortie.cpp
    tests/test_link_budget.cpp
    tests/test_study.cpp
    tests/test_swarm.cpp
    tests/test_telemetry_log.cpp
    tests/test_terrain.cpp
    tests/test_tracking.cpp
    tests/test_trajectory.cpp
    tests/test_utm.cpp
    tests/test_trainer.cpp
    tests/test_vehicle.cpp
    tests/test_yaw_estimator.cpp)
  target_link_libraries(kestrel_tests PRIVATE kestrel kestrel_render GTest::gtest_main Threads::Threads)
  target_compile_definitions(kestrel_tests PRIVATE KESTREL_SCENARIO_DIR="${CMAKE_CURRENT_SOURCE_DIR}/scenarios")
  # The example skill plug-in, and the same claiming to come from another compiler.
  foreach(plugin figure_eight figure_eight_other)
    add_library(${plugin} MODULE examples/figure_eight.cpp)
    target_include_directories(${plugin} PRIVATE include)
    target_link_libraries(${plugin} PRIVATE Eigen3::Eigen)
    add_dependencies(kestrel_tests ${plugin})
  endforeach()
  target_compile_definitions(figure_eight_other PRIVATE "KESTREL_CXX_LIBRARY=\"another library\"")
  target_link_libraries(kestrel_tests PRIVATE ${CMAKE_DL_LIBS})
  target_compile_definitions(kestrel_tests PRIVATE KESTREL_EXAMPLE_PLUGIN="$<TARGET_FILE:figure_eight>" KESTREL_OTHER_PLUGIN="$<TARGET_FILE:figure_eight_other>")
  include(GoogleTest)
  gtest_discover_tests(kestrel_tests DISCOVERY_TIMEOUT 60)
endif()

# Python bindings for the Gymnasium environment (pip install pybind11, then -DKESTREL_PYTHON=ON).
option(KESTREL_PYTHON "Build the kestrel_py Python module" OFF)
if(KESTREL_PYTHON)
  find_package(Python 3.10 COMPONENTS Interpreter Development.Module REQUIRED)
  if(NOT pybind11_DIR)
    execute_process(COMMAND ${Python_EXECUTABLE} -m pybind11 --cmakedir OUTPUT_VARIABLE pybind11_DIR OUTPUT_STRIP_TRAILING_WHITESPACE)
  endif()
  find_package(pybind11 CONFIG REQUIRED)
  set_target_properties(kestrel kestrel_render PROPERTIES POSITION_INDEPENDENT_CODE ON)
  pybind11_add_module(kestrel_py apps/kestrel_py.cpp bindings/flight_world.cpp bindings/render.cpp bindings/camera.cpp bindings/rollout.cpp)
  target_link_libraries(kestrel_py PRIVATE kestrel kestrel_render)
  set_target_properties(kestrel_py PROPERTIES LIBRARY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}
                        LIBRARY_OUTPUT_DIRECTORY_RELEASE ${CMAKE_BINARY_DIR} LIBRARY_OUTPUT_DIRECTORY_DEBUG ${CMAKE_BINARY_DIR}/debug)
endif()

# pip install: the module, the programs and the scenarios inside the Python package.
if(SKBUILD)
  set(KESTREL_PROGRAMS kestrel_sim kestrel_swarm kestrel_study kestrel_utm kestrel_mavlink kestrel_pilot kestrel_dis kestrel_logdiff kestrel_replay)
  add_custom_target(kestrel_wheel DEPENDS kestrel_py ${KESTREL_PROGRAMS})
  install(TARGETS kestrel_py LIBRARY DESTINATION .)
  install(TARGETS ${KESTREL_PROGRAMS} RUNTIME DESTINATION kestrel_tools/bin)
  install(DIRECTORY scenarios/ DESTINATION kestrel_tools/scenarios FILES_MATCHING PATTERN "*.cfg" PATTERN "*.csv")
  install(DIRECTORY models/ DESTINATION kestrel_tools/models FILES_MATCHING PATTERN "*.cfg" PATTERN "*.json")
  install(FILES dashboard/live/assets/beam/SHA256SUMS DESTINATION kestrel_tools)
  if(NOT MSVC AND NOT APPLE)  # run on systems with an older C++ library
    foreach(program ${KESTREL_PROGRAMS})
      target_link_options(${program} PRIVATE -static-libstdc++ -static-libgcc)
    endforeach()
  endif()
endif()

# The live ground station: the core library compiled to WebAssembly (emcmake cmake ...).
if(EMSCRIPTEN)
  add_executable(kestrel_live apps/kestrel_live_wasm.cpp)
  target_link_libraries(kestrel_live PRIVATE kestrel)
  set_target_properties(kestrel_live PROPERTIES RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})
  target_link_options(kestrel_live PRIVATE -sMODULARIZE=1 -sEXPORT_NAME=KestrelLive -sALLOW_MEMORY_GROWTH=1 -sSTACK_SIZE=4MB
                      -sENVIRONMENT=web,worker,node -sEXPORTED_RUNTIME_METHODS=ccall,cwrap,UTF8ToString,HEAPF64)
endif()

# Kestrel as a Windows program (docs/APP.md). It needs the site too: python -m kestrel_tools.app.
option(KESTREL_APP "Build the Windows app" OFF)
if(KESTREL_APP)
  FetchContent_Declare(webview2
    URL https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4443.33/microsoft.web.webview2.1.0.4443.33.nupkg
    URL_HASH SHA256=a570cb0767db31c525040c4f889aa32cedbd71ff92d5fc2e0e98b85f9530d44b
    DOWNLOAD_NAME webview2.zip
    SOURCE_SUBDIR headers-only)
  FetchContent_MakeAvailable(webview2)
  add_executable(kestrel_app WIN32 apps/kestrel_app.cpp apps/kestrel_app.rc)
  target_include_directories(kestrel_app PRIVATE ${webview2_SOURCE_DIR}/build/native/include)
  target_compile_definitions(kestrel_app PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN)
  target_link_libraries(kestrel_app PRIVATE ${webview2_SOURCE_DIR}/build/native/x64/WebView2LoaderStatic.lib dwmapi shell32 shlwapi ole32 version)
  # One file that runs on a PC without Visual C++'s libraries.
  set_target_properties(kestrel_app PROPERTIES OUTPUT_NAME Kestrel MSVC_RUNTIME_LIBRARY MultiThreaded)
endif()

# Single precision: the navigation filter compiled with float, for parts without a
# double-precision FPU, and checked for consistency by the same Monte Carlo test as double.
if(KESTREL_BUILD_TESTS)
  # The device firmware is included so the float build of what would ship is compiled too.
  add_library(kestrel_nav_f32 STATIC src/navigation/nav.cpp src/navigation/nav_filter.cpp firmware/device.cpp)
  target_include_directories(kestrel_nav_f32 PUBLIC include firmware)
  target_compile_definitions(kestrel_nav_f32 PUBLIC KESTREL_SCALAR=float)
  target_link_libraries(kestrel_nav_f32 PUBLIC Eigen3::Eigen)
  add_executable(kestrel_tests_f32 tests/test_precision.cpp)
  target_link_libraries(kestrel_tests_f32 PRIVATE kestrel_nav_f32 GTest::gtest_main)
  gtest_discover_tests(kestrel_tests_f32 DISCOVERY_TIMEOUT 60)
endif()

include(cmake/Quality.cmake)
