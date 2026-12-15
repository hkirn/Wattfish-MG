Name:       wattfish

# Bundled Python modules (incl. pycryptodome .so files) are private to the app
%global __provides_exclude_from ^%{_datadir}/%{name}/.*$
%global __requires_exclude_from ^%{_datadir}/%{name}/.*$

Summary:    Remote control for MG / SAIC vehicles
Version:    0.6.0
Release:    1
License:    MIT
Source0:    %{name}-%{version}.tar.bz2
Requires:   sailfishsilica-qt5 >= 0.10.9
Requires:   libsailfishapp-launcher
Requires:   pyotherside-qml-plugin-python3-qt5
Requires:   python3-base
# protected storage of the password
Requires:   libsailfishsecretscrypto
Requires:   sailfishsecretsdaemon
Requires:   sailfishsecretsdaemon-secretsplugins-default
Requires:   sailfishsecretsdaemon-cryptoplugins-default
# map on the position page
Requires:   qt5-qtgraphicaleffects
Requires:   qt5-qtdeclarative-import-positioning
Requires:   qt5-qtdeclarative-import-location
Requires:   qt5-plugin-geoservices-osm
Requires:   connman-qt5-declarative
# Renamed from MG4App: replaces the old package on installation
Obsoletes:  mg4app < 0.3.0
BuildRequires:  pkgconfig(sailfishapp) >= 1.0.2
BuildRequires:  pkgconfig(Qt5Core)
BuildRequires:  pkgconfig(Qt5Qml)
BuildRequires:  pkgconfig(Qt5Quick)
BuildRequires:  qt5-qttools-linguist
BuildRequires:  desktop-file-utils
BuildRequires:  python3-devel
BuildRequires:  python3-setuptools
BuildRequires:  gcc

%description
Unofficial Sailfish OS app to control MG (SAIC iSmart) vehicles: battery and
vehicle status, lock/unlock, climate and heating. Uses saic-python-client-ng
behind a brand-neutral provider interface.


%prep
%setup -q -n %{name}-%{version}

%build
%qmake5
%make_build

# saic_ismart_client_ng from the git submodule, backported to Python 3.11
python3 %{_sourcedir}/../tools/build_saic.py saic-build

# pycryptodome (C extension) is compiled for the target from the vendored sdist
rm -rf pycryptodome-build && mkdir pycryptodome-build
tar -xzf %{_sourcedir}/../third_party/pycryptodome-*.tar.gz -C pycryptodome-build --strip-components=1
cd pycryptodome-build
python3 setup.py build --build-lib "$PWD/lib"
cd ..

%install
%qmake5_install

cp -a pycryptodome-build/lib/Crypto %{buildroot}%{_datadir}/%{name}/python/vendor/
cp -a saic-build/saic_ismart_client_ng %{buildroot}%{_datadir}/%{name}/python/vendor/

install -Dm644 %{_sourcedir}/../LICENSE %{buildroot}%{_datadir}/licenses/%{name}/LICENSE

# license texts of the code built here (the wheels' ones are in python/vendor/LICENSES)
cp -a saic-build/LICENSES/* %{buildroot}%{_datadir}/%{name}/python/vendor/LICENSES/
CRYPTO_VERSION=$(sed -n 's/^Version: *//p' pycryptodome-build/PKG-INFO | head -n 1)
python3 %{_sourcedir}/../tools/collect_licenses.py add \
    %{buildroot}%{_datadir}/%{name}/python/vendor/LICENSES \
    pycryptodome "$CRYPTO_VERSION" "BSD-2-Clause AND Unlicense" https://www.pycryptodome.org \
    pycryptodome-build/LICENSE.rst pycryptodome-build/AUTHORS.rst \
    pycryptodome-build/Doc/LEGAL/copy/LICENSE.libtom \
    pycryptodome-build/Doc/LEGAL/copy/LICENSE.orig \
    pycryptodome-build/Doc/LEGAL/copy/LICENSE.python-2.2
find %{buildroot}%{_datadir}/%{name}/python/vendor/Crypto -type d -name SelfTest -prune -exec rm -rf {} +
find %{buildroot}%{_datadir}/%{name}/python -type d -name __pycache__ -prune -exec rm -rf {} +
chmod 755 %{buildroot}%{_bindir}/wattfish-cli

desktop-file-install --delete-original \
  --dir %{buildroot}%{_datadir}/applications \
  %{buildroot}%{_datadir}/applications/*.desktop

%files
%defattr(-,root,root,-)
%{_datadir}/licenses/%{name}
%{_bindir}/wattfish-cli
%{_datadir}/%{name}
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/*/apps/%{name}.png
