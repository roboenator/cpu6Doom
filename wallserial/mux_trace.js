// Run as a DevTools Snippet in the WebCenREE tab. Edit this port for local CRTs.
(() => {
    const portIndex = 2;
    const limit = 16384;
    const cpu = window.cpu;
    const hardware = window.bpl?.run_hw;
    const port = window.io_mux?.muxports?.[portIndex];
    const masks = [0x1f, 0x3f, 0x7f, 0xff];
    if (!Array.isArray(hardware) || typeof port?.write_data !== 'function' ||
        !Number.isInteger(port._bit_len) || cpu?.timer_mode !== 0) {
        throw new Error('Use local WebCenREE with Timer Interrupt set to Cycle Locked.');
    }
    if (window.cpu6MuxTrace) {
        throw new Error('Stop the previous capture with cpu6MuxTrace.stop().');
    }

    const previous = Object.getOwnPropertyDescriptor(port, 'write_data');
    const original = port.write_data;
    const events = [];
    let cycles = 0;
    let stepSize = 0;
    let truncated = false;
    const counter = {
        run(count) {
            cycles += count;
            stepSize = Math.max(stepSize, count);
        },
    };
    const trace = {
        stop() {
            if (window.cpu6MuxTrace !== trace) {
                throw new Error('Capture is no longer active.');
            }
            const index = hardware.indexOf(counter);
            if (index !== -1) {
                hardware.splice(index, 1);
            }
            if (previous) {
                Object.defineProperty(port, 'write_data', previous);
            } else {
                delete port.write_data;
            }
            delete window.cpu6MuxTrace;
            return {
                point: 'mux', port: portIndex, tickCycles: 83333, stepSize,
                cycleLocked: cpu.timer_mode === 0, truncated, events,
            };
        },
    };
    port.write_data = function (value) {
        if (events.length < limit) {
            const timeUs = Math.round(performance.now() * 1000);
            events.push([timeUs, cycles, value & masks[this._bit_len]]);
        } else {
            truncated = true;
        }
        return original.call(this, value);
    };
    hardware.push(counter);
    window.cpu6MuxTrace = trace;
    console.info(`Capturing MUX${portIndex}. Run the test, then use cpu6MuxTrace.stop().`);
})();
