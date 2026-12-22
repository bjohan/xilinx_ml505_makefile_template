from functions.function_ids import functionId
import functions.debug_core
import functions.mdio_interface
import functions.gpio
import functions.lcd_display
import functions.xadc
import functions.stream
import functions.spi_flash
import functions.flash
import functions.config
import functions.macro
functionName = {v: k for k, v in functionId.items()}
functionMap = {
                functionId['debug_core']:functions.debug_core.DebugCore,
                functionId['mdio_interface']:functions.mdio_interface.MdioInterface,
                functionId['gpio']:functions.gpio.Gpio,
                functionId['lcd_display']:functions.lcd_display.LcdDisplay,
                functionId['xadc']:functions.xadc.Xadc,
                functionId['stream']:functions.stream.Stream,
                functionId['spi_flash']:functions.spi_flash.SpiFlash,
                functionId['flash']:functions.flash.Flash,
                functionId['config']:functions.config.Config,
                functionId['macro']:functions.macro.Macro,
}
