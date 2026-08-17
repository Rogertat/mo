module.exports = {
  jsPDF: function jsPDF() {
    this.text = jest.fn()
    this.addPage = jest.fn()
    this.save = jest.fn()
    this.setFontSize = jest.fn()
    this.setTextColor = jest.fn()
    this.internal = { pageSize: { getWidth: () => 210, getHeight: () => 297 } }
  },
}
