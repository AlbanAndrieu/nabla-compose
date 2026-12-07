<?xml version="1.0"?>
<!-- dmacvicar/libvirt 0.8 declares every file disk raw: give the system disk, a qcow2
     overlay of the nocloud base, its real driver type (else UEFI finds no boot disk). -->
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output omit-xml-declaration="yes" indent="yes"/>
  <xsl:template match="node()|@*">
    <xsl:copy>
      <xsl:apply-templates select="node()|@*"/>
    </xsl:copy>
  </xsl:template>
  <xsl:template match="/domain/devices/disk[@device='disk'][substring(source/@file, string-length(source/@file) - 5) = '.qcow2']/driver/@type">
    <xsl:attribute name="type">qcow2</xsl:attribute>
  </xsl:template>
</xsl:stylesheet>
