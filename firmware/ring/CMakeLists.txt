cmake_minimum_required(VERSION 3.20.0)
list(APPEND EXTRA_ZEPHYR_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/../modules/onion)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(onion_ring)

target_include_directories(app PRIVATE ../lib ../common src)
target_sources(app PRIVATE
	src/main.c
	src/ble.c
	src/store.c
	src/dfu.c
	src/sensors_hw.c
	src/haptic.c
	src/power.c
	../lib/ring_hr.c
	../lib/ring_proto.c
	../lib/ring_haptic.c
	../lib/ring_power.c
)

if(CONFIG_SOC_POSIX AND CONFIG_MCUMGR_GRP_IMG)
  # BabbleSim boards have no FLASH_LOAD_OFFSET; the simulated image runs "from" slot 0 at 0.
  zephyr_compile_definitions(CONFIG_FLASH_LOAD_OFFSET=0)
endif()
