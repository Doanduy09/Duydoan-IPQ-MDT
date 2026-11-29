'use strict';
'require form';
'require rpc';
'require uci';
'require view';

var callGetStatus = rpc.declare({
	object: 'luci.turboacc',
	method: 'getStatus'
});

return view.extend({
	load: function() {
		return Promise.all([
			callGetStatus(),
			uci.load('firewall')
		]);
	},

	render: function(data) {
		var st = data[0] || {};
		var m = new form.Map('firewall', _('TurboACC (HNAT / PPE)'),
			_('Hardware Flow Offload (MediaTek PPE / WED) & FullCone NAT cho Kernel 6.18.'));

		var s = m.section(form.NamedSection, '_status', 'status', _('Trạng thái tăng tốc'));
		s.anonymous = true;
		s.render = function() {
			return E('table', { 'class': 'table' }, [
				E('tr', { 'class': 'tr' }, [ E('td', { 'class': 'td left' }, _('FastPath Engine')), E('td', { 'class': 'td left' }, E('strong', { 'style': 'color:#15803d' }, st.engine || '—')) ]),
				E('tr', { 'class': 'tr' }, [ E('td', { 'class': 'td left' }, _('WED Wi-Fi Offload')), E('td', { 'class': 'td left' }, st.wed || '—') ]),
				E('tr', { 'class': 'tr' }, [ E('td', { 'class': 'td left' }, _('FullCone NAT')), E('td', { 'class': 'td left' }, st.fullcone || '—') ]),
				E('tr', { 'class': 'tr' }, [ E('td', { 'class': 'td left' }, _('TCP CCA')), E('td', { 'class': 'td left' }, (st.tcpcca || '—').toUpperCase()) ]),
				st.has_ppe ? E('tr', { 'class': 'tr' }, [ E('td', { 'class': 'td left' }, _('PPE0 / PPE1 Bound Entries')), E('td', { 'class': 'td left' }, String(st.ppe0_bound || 0) + ' / ' + String(st.ppe1_bound || 0)) ]) : E('span')
			]);
		};

		var cfg = m.section(form.TypedSection, 'defaults', _('Cấu hình tăng tốc'));
		cfg.anonymous = true;
		cfg.addremove = false;

		var o = cfg.option(form.Flag, 'flow_offloading', _('Software Flow Offloading'));
		o.rmempty = false;

		o = cfg.option(form.Flag, 'flow_offloading_hw', _('Hardware Flow Offloading (PPE / WED)'));
		o.depends('flow_offloading', '1');
		o.rmempty = false;

		o = cfg.option(form.Flag, 'fullcone', _('FullCone NAT (IPv4)'));
		o.rmempty = false;

		return m.render();
	}
});
