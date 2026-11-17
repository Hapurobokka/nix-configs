"""Private-bus logind fixture; no host bus, real sleep, credentials or devices."""
import asyncio
import os
from pathlib import Path
from dbus_next.aio import MessageBus
from dbus_next.constants import PropertyAccess
from dbus_next.service import ServiceInterface, method, signal, dbus_property


def event(text):
    with Path('/test/sleep-events.log').open('a') as out:
        out.write(text + '\n')


class Session(ServiceInterface):
    def __init__(self):
        super().__init__('org.freedesktop.login1.Session')

    @dbus_property(access=PropertyAccess.READ)
    def Id(self) -> 's':
        return 'test'

    @method()
    def SetLockedHint(self, locked: 'b'):
        event('hint ' + str(locked))

    @signal()
    def Unlock(self):
        pass


class Manager(ServiceInterface):
    def __init__(self, session):
        super().__init__('org.freedesktop.login1.Manager')
        self.session = session

    @dbus_property(access=PropertyAccess.READ)
    def BlockInhibited(self) -> 's':
        return ''

    @method()
    def GetSession(self, identifier: 's') -> 'o':
        return '/org/freedesktop/login1/session/test'

    @method()
    def Inhibit(self, what: 's', who: 's', why: 's', mode: 's') -> 'h':
        event('inhibit ' + what + ' ' + mode)
        reader, writer = os.pipe()
        loop = asyncio.get_running_loop()
        def released():
            if os.read(reader, 16) == b'':
                event('released')
                loop.remove_reader(reader)
                os.close(reader)
        loop.add_reader(reader, released)
        # Send the real fd before closing this fixture's copy; the client's
        # remaining copy holds the delay lease until Hypridle receives Locked.
        loop.call_later(0.2, os.close, writer)
        return writer

    @signal()
    def PrepareForSleep(self, sleeping: 'b') -> 'b':
        return sleeping

    @method()
    def TestSleep(self, sleeping: 'b'):
        event('prepare ' + str(sleeping))
        self.PrepareForSleep(sleeping)

    @method()
    def TestUnlock(self):
        self.session.Unlock()


async def main():
    assert os.environ.get('HOME') == '/home/test' and os.environ.get('XDG_RUNTIME_DIR') == '/run/test'
    assert os.environ.get('DBUS_SYSTEM_BUS_ADDRESS') == os.environ['DBUS_SESSION_BUS_ADDRESS']
    assert not Path('/home/hapu').exists()
    bus = await MessageBus(bus_address=os.environ['DBUS_SESSION_BUS_ADDRESS'], negotiate_unix_fd=True).connect()
    session = Session()
    bus.export('/org/freedesktop/login1/session/test', session)
    bus.export('/org/freedesktop/login1/session/auto', session)
    bus.export('/org/freedesktop/login1', Manager(session))
    await bus.request_name('org.freedesktop.login1')
    Path('/test/logind-ready').touch()
    await asyncio.Future()


asyncio.run(main())
