A generated deck alone cannot establish SRAM timing. For sign-off, inspect waveforms at the far end and check data retention.

Before tuning drivers or yield, establish read, write, hold, sense and recovery margins. Trace TIME_CONTROL from clock and selects through replicas, enables, precharge and sense isolation. Say which waveform checks ran.
Keep topology separate from sizing and timing policy. Derive loads from physical routes. Treat equivalent cells as approximations.
Start layout with the bitcell, then read and write periphery, decoder and wordline drivers, and finally control. Favor a square controller beside the decoder and periphery. Size replica paths for worst-case delay. Inspect the layout PNG for routing and placement after physical changes.
