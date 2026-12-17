from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.slider import Slider
from kivy.uix.popup import Popup
from kivy.uix.filechooser import FileChooserListView
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.utils import platform
from jnius import autoclass
import wave
import struct
import math
import os
import json

def create_default_sound(filename="battery_alarm.wav"):
    if os.path.exists(filename):
        return
    sample_rate = 44100
    duration = 1.0
    n_samples = int(sample_rate * duration)
    with wave.open(filename, 'w') as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        for i in range(n_samples):
            freq = 1000 if (i // 5000) % 2 == 0 else 1400
            val = int(0.8 * 32767.0 * math.sin(2.0 * math.pi * freq * i / sample_rate))
            wav_file.writeframes(struct.pack('<h', val))

class BatteryAlarmApp(App):
    def build(self):
        self.is_monitoring = False
        self.alarm_playing = False
        self.alarm_sound = None
        self.target_level = 99
        self.config_file = "alarm_settings.json"
        self.default_sound = "battery_alarm.wav"

        if platform == 'android':
            Clock.schedule_once(self.request_all_permissions, 0.5)

        create_default_sound(self.default_sound)
        self.sound_path = self.load_saved_sound()
        self.load_audio_file(self.sound_path)

        layout = BoxLayout(orientation='vertical', padding=20, spacing=12)

        self.percent_label = Label(
            text="Battery: --%",
            font_size='40sp',
            bold=True,
            color=(0.2, 0.8, 1, 1)
        )
        layout.add_widget(self.percent_label)

        self.target_label = Label(
            text=f"Target Limit: {self.target_level}%",
            font_size='24sp',
            bold=True,
            color=(1, 0.8, 0.2, 1)
        )
        layout.add_widget(self.target_label)

        control_box = BoxLayout(orientation='horizontal', size_hint=(1, 0.16), spacing=10)
        minus_btn = Button(text="-", font_size='28sp', size_hint=(0.2, 1))
        minus_btn.bind(on_press=self.decrease_limit)

        self.limit_slider = Slider(min=10, max=100, value=self.target_level, step=1)
        self.limit_slider.bind(value=self.on_slider_change)

        plus_btn = Button(text="+", font_size='28sp', size_hint=(0.2, 1))
        plus_btn.bind(on_press=self.increase_limit)

        control_box.add_widget(minus_btn)
        control_box.add_widget(self.limit_slider)
        control_box.add_widget(plus_btn)
        layout.add_widget(control_box)

        sound_box = BoxLayout(orientation='horizontal', size_hint=(1, 0.16), spacing=10)
        sound_name = os.path.basename(self.sound_path)
        self.sound_label = Label(
            text=f"Tone: {sound_name[:18]}",
            font_size='16sp',
            size_hint=(0.6, 1)
        )
        select_sound_btn = Button(
            text="SELECT SOUND",
            font_size='16sp',
            size_hint=(0.4, 1),
            background_color=(0.2, 0.5, 0.9, 1)
        )
        select_sound_btn.bind(on_press=self.open_file_chooser)

        sound_box.add_widget(self.sound_label)
        sound_box.add_widget(select_sound_btn)
        layout.add_widget(sound_box)

        perm_btn = Button(
            text="GRANT PERMISSIONS & BACKGROUND RUN",
            font_size='15sp',
            size_hint=(1, 0.13),
            background_color=(0.4, 0.4, 0.5, 1)
        )
        perm_btn.bind(on_press=self.request_all_permissions)
        layout.add_widget(perm_btn)

        self.status_label = Label(
            text="Status: Off\n(Set limit & tap Start)",
            font_size='18sp',
            halign='center'
        )
        layout.add_widget(self.status_label)

        self.toggle_btn = Button(
            text=f"START ALARM ({self.target_level}%)",
            font_size='22sp',
            size_hint=(1, 0.22),
            background_color=(0.1, 0.7, 0.3, 1)
        )
        self.toggle_btn.bind(on_press=self.toggle_monitoring)
        layout.add_widget(self.toggle_btn)

        Clock.schedule_interval(self.check_battery, 2.0)
        self.check_battery(0)

        return layout

    def request_all_permissions(self, *args):
        if platform != 'android':
            return
        try:
            from android.permissions import request_permissions, Permission
            perms = [
                Permission.READ_EXTERNAL_STORAGE,
                Permission.WRITE_EXTERNAL_STORAGE,
                Permission.WAKE_LOCK
            ]
            if hasattr(Permission, 'READ_MEDIA_AUDIO'):
                perms.append(Permission.READ_MEDIA_AUDIO)
            if hasattr(Permission, 'POST_NOTIFICATIONS'):
                perms.append(Permission.POST_NOTIFICATIONS)
            
            request_permissions(perms)
        except Exception as e:
            print("Permission request error:", e)

        try:
            BuildVersion = autoclass('android.os.Build$VERSION')
            if BuildVersion.SDK_INT >= 23:
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                Intent = autoclass('android.content.Intent')
                Settings = autoclass('android.provider.Settings')
                Uri = autoclass('android.net.Uri')
                Context = autoclass('android.content.Context')

                activity = PythonActivity.mActivity
                pm = activity.getSystemService(Context.POWER_SERVICE)
                pkg_name = activity.getPackageName()

                if not pm.isIgnoringBatteryOptimizations(pkg_name):
                    intent = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS)
                    intent.setData(Uri.parse("package:" + pkg_name))
                    activity.startActivity(intent)
        except Exception as e:
            print("Battery optimization error:", e)

    def load_saved_sound(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    data = json.load(f)
                    path = data.get("sound_path", self.default_sound)
                    if os.path.exists(path):
                        return path
            except Exception:
                pass
        return self.default_sound

    def save_sound_path(self, path):
        try:
            with open(self.config_file, 'w') as f:
                json.dump({"sound_path": path}, f)
        except Exception:
            pass

    def load_audio_file(self, path):
        self.stop_alarm_sound()
        self.alarm_sound = SoundLoader.load(path)
        if self.alarm_sound:
            self.alarm_sound.loop = True

    def open_file_chooser(self, instance):
        if platform == 'android':
            try:
                from android.permissions import request_permissions, Permission
                perms = [Permission.READ_EXTERNAL_STORAGE]
                if hasattr(Permission, 'READ_MEDIA_AUDIO'):
                    perms.append(Permission.READ_MEDIA_AUDIO)
                request_permissions(perms)
            except Exception:
                pass

        start_path = "/storage/emulated/0" if os.path.exists("/storage/emulated/0") else os.path.expanduser("~")
        
        popup_layout = BoxLayout(orientation='vertical', spacing=10, padding=10)
        filechooser = FileChooserListView(
            path=start_path,
            filters=['*.mp3', '*.wav', '*.ogg', '*.m4a']
        )
        popup_layout.add_widget(filechooser)

        btn_box = BoxLayout(orientation='horizontal', size_hint=(1, 0.15), spacing=10)
        select_btn = Button(text="Select", background_color=(0.1, 0.7, 0.3, 1))
        default_btn = Button(text="Default", background_color=(0.6, 0.6, 0.2, 1))
        cancel_btn = Button(text="Cancel", background_color=(0.8, 0.2, 0.2, 1))

        btn_box.add_widget(select_btn)
        btn_box.add_widget(default_btn)
        btn_box.add_widget(cancel_btn)
        popup_layout.add_widget(btn_box)

        popup = Popup(title="Choose Audio File (.mp3, .wav, .ogg)", content=popup_layout, size_hint=(0.95, 0.85))

        def on_select(btn):
            if filechooser.selection:
                chosen_file = filechooser.selection[0]
                self.sound_path = chosen_file
                self.load_audio_file(chosen_file)
                self.save_sound_path(chosen_file)
                self.sound_label.text = f"Tone: {os.path.basename(chosen_file)[:18]}"
                popup.dismiss()

        def on_default(btn):
            self.sound_path = self.default_sound
            self.load_audio_file(self.default_sound)
            self.save_sound_path(self.default_sound)
            self.sound_label.text = "Tone: Default Beep"
            popup.dismiss()

        select_btn.bind(on_press=on_select)
        default_btn.bind(on_press=on_default)
        cancel_btn.bind(on_press=popup.dismiss)

        popup.open()

    def on_slider_change(self, instance, value):
        self.target_level = int(value)
        self.update_limit_ui()

    def decrease_limit(self, instance):
        if self.target_level > 10:
            self.target_level -= 1
            self.limit_slider.value = self.target_level
            self.update_limit_ui()

    def increase_limit(self, instance):
        if self.target_level < 100:
            self.target_level += 1
            self.limit_slider.value = self.target_level
            self.update_limit_ui()

    def update_limit_ui(self):
        self.target_label.text = f"Target Limit: {self.target_level}%"
        if not self.is_monitoring:
            self.toggle_btn.text = f"START ALARM ({self.target_level}%)"
        else:
            self.status_label.text = f"Monitoring Active...\nWill ring at {self.target_level}%"

    def get_battery_percentage(self):
        try:
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            Intent = autoclass('android.content.Intent')
            IntentFilter = autoclass('android.content.IntentFilter')
            BatteryManager = autoclass('android.os.BatteryManager')

            activity = PythonActivity.mActivity
            ifilter = IntentFilter(Intent.ACTION_BATTERY_CHANGED)
            battery_status = activity.registerReceiver(None, ifilter)

            level = battery_status.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            scale = battery_status.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
            return int((level / float(scale)) * 100)
        except Exception:
            return -1

    def toggle_monitoring(self, instance):
        if not self.is_monitoring:
            self.is_monitoring = True
            self.toggle_btn.text = "STOP ALARM"
            self.toggle_btn.background_color = (0.9, 0.2, 0.2, 1)
            self.status_label.text = f"Monitoring Active...\nWill ring at {self.target_level}%"
            self.status_label.color = (0.3, 1, 0.3, 1)
        else:
            self.is_monitoring = False
            self.stop_alarm_sound()
            self.toggle_btn.text = f"START ALARM ({self.target_level}%)"
            self.toggle_btn.background_color = (0.1, 0.7, 0.3, 1)
            self.status_label.text = "Status: Off"
            self.status_label.color = (1, 1, 1, 1)

    def check_battery(self, dt):
        percent = self.get_battery_percentage()
        if percent != -1:
            self.percent_label.text = f"Battery: {percent}%"
            
            if self.is_monitoring and percent >= self.target_level:
                self.status_label.text = f"LIMIT REACHED ({self.target_level}%+)!\nUnplug Charger!"
                self.status_label.color = (1, 0.3, 0.3, 1)
                if not self.alarm_playing and self.alarm_sound:
                    self.alarm_sound.play()
                    self.alarm_playing = True
        else:
            self.percent_label.text = "Battery: Error"

    def stop_alarm_sound(self):
        if self.alarm_sound and self.alarm_playing:
            self.alarm_sound.stop()
            self.alarm_playing = False

    def on_stop(self):
        self.stop_alarm_sound()

if __name__ == '__main__':
    BatteryAlarmApp().run()
