"""Connect WebCenREE's imxu protocol to CenturionGFX over local TCP."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import socket
import struct
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from CenturionGFX.native_packets import MAX_RECORD, PacketError, decode_packet, describe, is_packet
from wallserial import imxu


LOOPBACK = '127.0.0.1'
CHUNK_BYTES = 4096
MAX_QUEUED_BYTES = 65536
MAX_TRACE_BYTES = 16384


class ArrivalTrace:
    def __init__(self):
        self.events = []
        self.byte_count = 0
        self.truncated = False

    def record(self, data):
        if not data or self.truncated:
            return
        if self.byte_count + len(data) > MAX_TRACE_BYTES:
            self.truncated = True
            return
        self.events.append((perf_counter_ns() // 1000, data.hex()))
        self.byte_count += len(data)

    def write(self, output):
        json.dump({'point': 'bridge', 'events': self.events,
                   'truncated': self.truncated}, output)
        output.write('\n')


class PacketLog:
    """Observe record boundaries on a copy of the guest-to-PC stream."""

    def __init__(self, report=None):
        self.report = report or (lambda message: print(message, flush=True))
        self.reset()

    def reset(self):
        self.buffer = bytearray()
        self.dropping = False

    def feed(self, data):
        for value in data:
            if value in (10, 13):
                if is_packet(self.buffer):
                    size = len(self.buffer)
                    if self.dropping:
                        self.report(f'MUX compact record rejected: more than {size} bytes')
                    else:
                        try:
                            description = describe(decode_packet(bytes(self.buffer)))
                            self.report(f'MUX {size:3} B  {description}')
                        except PacketError as exc:
                            self.report(f'MUX {size:3} B  compact record rejected: {exc}')
                self.reset()
            elif len(self.buffer) < MAX_RECORD:
                self.buffer.append(value)
            else:
                self.dropping = True


class TcpSerialChannel:
    index = 0

    def __init__(self, listener, trace=None, packet_log=None):
        self.listener = listener
        self.trace = trace
        self.packet_log = packet_log
        self.peer = None
        self.outgoing = bytearray()
        self.status_sent = False

    def reset_status(self):
        self.status_sent = False

    def set_status(self, _mode):
        # The byte stream has no physical modem control lines.
        self.reset_status()

    def disconnect(self):
        if self.peer is not None:
            self.peer.close()
            self.peer = None
        self.outgoing.clear()
        self.reset_status()

    def send(self, data):
        if self.trace is not None:
            self.trace.record(data)
        if self.packet_log is not None:
            self.packet_log.feed(data)
        if self.peer is None:
            return
        if len(self.outgoing) + len(data) > MAX_QUEUED_BYTES:
            print('CenturionGFX stopped reading. Reconnect the TCP client.', flush=True)
            self.disconnect()
            return
        self.outgoing.extend(data)

    def poll(self):
        if self.peer is None:
            try:
                self.peer, _ = self.listener.accept()
            except BlockingIOError:
                return b''
            self.peer.setblocking(False)
            self.reset_status()
            print('CenturionGFX connected.', flush=True)

        incoming = b''
        try:
            incoming = self.peer.recv(CHUNK_BYTES)
            if not incoming:
                self.disconnect()
                return b''
        except BlockingIOError:
            pass
        except OSError:
            self.disconnect()
            return b''

        if self.outgoing:
            try:
                sent = self.peer.send(self.outgoing)
                del self.outgoing[:sent]
            except BlockingIOError:
                pass
            except OSError:
                self.disconnect()
        return incoming


class Mux3Service(imxu.IMXPService):
    def __init__(self, listener, trace=None, packet_log=None):
        super().__init__([], [])
        self.channel = TcpSerialChannel(listener, trace, packet_log)
        self.serial_rx_debug = packet_log is None
        self.channels = [self.channel]
        self.ports = [('tcp', 'CenturionGFX', None)]
        self.ext_ids = [3]
        self.reported_peer = None

    def chan_reset_status(self):
        super().chan_reset_status()
        if self.channel.packet_log is not None:
            self.channel.packet_log.reset()
        self.reported_peer = None

    def process(self):
        data = self.channel.poll()
        session = self.last_ses
        if session is None or session.ses is None:
            return

        # The WebCenREE external serial status byte uses bit 0 for CTS.
        state = self.channel.peer is not None
        try:
            if state != self.reported_peer:
                session.ses.send(struct.pack('<HBB', 0x1830, self.channel.index, state))
                self.reported_peer = state
            if data:
                session.chan_send(self.channel.index, data)
        except OSError:
            self.last_ses = None
            self.reported_peer = None


class WebCenRequest(imxu.EtheriaRequest):
    def try_upgrade(self):
        if self.headers.get('Origin') != 'https://eciv.net':
            return False
        return super().try_upgrade()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ws-port', type=int, default=42646)
    parser.add_argument('--tcp-port', type=int, default=42647)
    parser.add_argument('--log-packets', action='store_true',
                        help='print decoded compact SYS002 records')
    parser.add_argument('--trace', type=Path, metavar='FILE',
                        help='save serial arrival timestamps and bytes on exit')
    args = parser.parse_args()
    try:
        with socket.create_server((LOOPBACK, args.tcp_port)) as listener:
            listener.setblocking(False)
            trace = ArrivalTrace() if args.trace is not None else None
            packet_log = PacketLog() if args.log_packets else None
            service = Mux3Service(listener, trace, packet_log)
            with imxu.EtheriaServer((LOOPBACK, args.ws_port), WebCenRequest, service) as server:
                capture = args.trace.open('x', encoding='utf-8') if trace else nullcontext()
                with capture as output:
                    print(f'WebCenREE: ws://{LOOPBACK}:{server.server_port}/', flush=True)
                    print(f'CenturionGFX: socket://{LOOPBACK}:{listener.getsockname()[1]}',
                          flush=True)
                    try:
                        server.serve_forever(0.01)
                    finally:
                        service.channel.disconnect()
                        if trace is not None:
                            trace.write(output)
                            print(f'MUX trace saved to {args.trace}', flush=True)
    except KeyboardInterrupt:
        return 0
    except OSError as exc:
        print(f'MUX bridge: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
