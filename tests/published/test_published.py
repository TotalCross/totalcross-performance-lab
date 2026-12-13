"""Exercise the foreground app on one Device Farm device for ten seconds."""
import os, subprocess, time, unittest
from pathlib import Path
out=Path(os.environ['DEVICEFARM_LOG_DIR'])
class Startup(unittest.TestCase):
    def test_foreground(self):
        if os.environ['DEVICEFARM_DEVICE_PLATFORM_NAME'].lower()=='android':
            def adb(*args):
                return subprocess.check_output(['adb','shell',*args],text=True,timeout=20)
            package=Path('package.txt').read_text().strip()
            component=adb('cmd','package','resolve-activity','--brief',package).strip().splitlines()[-1]
            self.assertTrue(component.startswith(package+'/'),component)
            print(adb('am','start','-W','-n',component))
            def check():
                state=adb('dumpsys','activity','activities')
                self.assertTrue(any(package+'/' in line for line in state.splitlines()
                                    if 'ResumedActivity' in line or 'topResumedActivity' in line))
                return adb('pidof',package).strip()
            def screenshot(i):
                (out/f'android-{i}.png').write_bytes(subprocess.check_output(['adb','exec-out','screencap','-p'],timeout=20))
        else:
            from appium import webdriver
            from appium.options.ios import XCUITestOptions
            options=XCUITestOptions()
            options.platform_name='iOS'
            options.automation_name='XCUITest'
            options.set_capability('appium:autoLaunch',True)
            driver=webdriver.Remote('http://127.0.0.1:4723',options=options)
            self.addCleanup(driver.quit)
            apps=driver.execute_script('mobile: listApps',{'applicationType':'User','returnAttributes':['CFBundleIdentifier','CFBundleName','CFBundleDisplayName']})
            bundle,=[b for b,m in apps.items() if 'releaseprobe' in (b+str(m)).lower().replace(' ','') or b==Path('package.txt').read_text().strip()]
            def check():
                info=driver.execute_script('mobile: activeAppInfo')
                self.assertEqual(info['bundleId'],bundle)
                return str(info['pid'])
            def screenshot(i):
                self.assertTrue(driver.save_screenshot(str(out/f'ios-{i}.png')))
        time.sleep(2)
        pid=check()
        self.assertTrue(pid)
        screenshot(0)
        start=time.monotonic()
        while time.monotonic()-start<10:
            time.sleep(.75)
            self.assertEqual(check(),pid)
        screenshot(10)
        print('PASS: same foreground app and process for 10 seconds')
