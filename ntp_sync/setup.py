from setuptools import find_packages, setup

package_name = 'ntp_sync'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(),
    install_requires=['setuptools', 'ntplib'],
    zip_safe=True,
    maintainer='Yizhou QIAN',
    maintainer_email='qyz920@users.noreply.github.com',
    description='NTP time sync node (UDP-based offset measurement)',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'ntp_sync_node = ntp_sync.ntp_sync_node:main',
        ],
    },
)
