import { useState, useEffect } from 'react'
import { Button } from '@/components/ui/button.jsx'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Textarea } from '@/components/ui/textarea.jsx'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group.jsx'
import { Slider } from '@/components/ui/slider.jsx'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs.jsx'
import { Progress } from '@/components/ui/progress.jsx'
import { Upload, Wand2, Image, Eraser, Settings, Download, Loader2, User, LogOut, Crown } from 'lucide-react'
import './App.css'

const API_BASE = '/api'

function App() {
  // 认证状态
  const [isAuthenticated, setIsAuthenticated] = useState(false)
  const [user, setUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(true)
  
  // 应用状态
  const [currentStep, setCurrentStep] = useState(1)
  const [uploadedImage, setUploadedImage] = useState(null)
  const [uploadedFilename, setUploadedFilename] = useState('')
  const [aiPrompts, setAiPrompts] = useState([])
  const [selectedPrompt, setSelectedPrompt] = useState('')
  const [generatedImages, setGeneratedImages] = useState([])
  const [selectedImage, setSelectedImage] = useState('')
  const [processedImage, setProcessedImage] = useState('')
  const [optimizedImage, setOptimizedImage] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [brightness, setBrightness] = useState([100])
  const [contrast, setContrast] = useState([100])
  const [overlayText, setOverlayText] = useState('')

  // 检查认证状态
  useEffect(() => {
    const token = localStorage.getItem('access_token')
    if (token) {
      fetchUserProfile(token)
    } else {
      setAuthLoading(false)
    }
  }, [])

  const fetchUserProfile = async (token) => {
    try {
      const response = await fetch(`${API_BASE}/user/profile`, {
        headers: {
          'Authorization': `Bearer ${token}`
        }
      })
      
      if (response.ok) {
        const data = await response.json()
        setUser(data.user)
        setIsAuthenticated(true)
      } else {
        localStorage.removeItem('access_token')
      }
    } catch (error) {
      console.error('获取用户信息失败:', error)
      localStorage.removeItem('access_token')
    } finally {
      setAuthLoading(false)
    }
  }

  const makeAuthenticatedRequest = async (url, options = {}) => {
    const token = localStorage.getItem('access_token')
    return fetch(url, {
      ...options,
      headers: {
        ...options.headers,
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json'
      }
    })
  }

  const handleImageUpload = async (event) => {
    const file = event.target.files[0]
    if (file) {
      const reader = new FileReader()
      reader.onload = async (e) => {
        const base64Image = e.target.result
        setUploadedImage(base64Image)
        
        try {
          setIsLoading(true)
          const response = await makeAuthenticatedRequest(`${API_BASE}/upload`, {
            method: 'POST',
            body: JSON.stringify({ image: base64Image })
          })
          
          const data = await response.json()
          if (response.ok) {
            setUploadedFilename(data.filename)
            setCurrentStep(2)
            // 刷新用户配额信息
            await refreshUserProfile()
          } else {
            alert('上传失败: ' + data.error)
          }
        } catch (error) {
          console.error('Upload error:', error)
          alert('上传过程中发生错误')
        } finally {
          setIsLoading(false)
        }
      }
      reader.readAsDataURL(file)
    }
  }

  const generateAIPrompts = async () => {
    if (!uploadedFilename) {
      alert('请先上传图片！')
      return
    }
    
    setIsLoading(true)
    try {
      const response = await makeAuthenticatedRequest(`${API_BASE}/generate_prompts`, {
        method: 'POST',
        body: JSON.stringify({ filename: uploadedFilename })
      })
      
      const data = await response.json()
      if (response.ok) {
        setAiPrompts(data.prompts)
        setCurrentStep(3)
        await refreshUserProfile()
      } else {
        alert('生成提示词失败: ' + data.error)
      }
    } catch (error) {
      console.error('Generate prompts error:', error)
      alert('生成提示词过程中发生错误')
    } finally {
      setIsLoading(false)
    }
  }

  const generateAIImages = async () => {
    if (!selectedPrompt) {
      alert('请选择一个提示词！')
      return
    }
    
    setIsLoading(true)
    try {
      const response = await makeAuthenticatedRequest(`${API_BASE}/generate_images`, {
        method: 'POST',
        body: JSON.stringify({ 
          filename: uploadedFilename,
          prompt: selectedPrompt 
        })
      })
      
      const data = await response.json()
      if (response.ok) {
        setGeneratedImages(data.images)
        setCurrentStep(4)
        await refreshUserProfile()
      } else {
        alert('生成AI头图失败: ' + data.error)
      }
    } catch (error) {
      console.error('Generate images error:', error)
      alert('生成AI头图过程中发生错误')
    } finally {
      setIsLoading(false)
    }
  }

  const removeWatermark = async () => {
    if (!selectedImage) {
      alert('请选择一张图片！')
      return
    }
    
    setIsLoading(true)
    try {
      const response = await makeAuthenticatedRequest(`${API_BASE}/remove_watermark`, {
        method: 'POST',
        body: JSON.stringify({ image_path: selectedImage })
      })
      
      const data = await response.json()
      if (response.ok) {
        setProcessedImage(data.image)
        setCurrentStep(5)
        await refreshUserProfile()
      } else {
        alert('去水印失败: ' + data.error)
      }
    } catch (error) {
      console.error('Remove watermark error:', error)
      alert('去水印过程中发生错误')
    } finally {
      setIsLoading(false)
    }
  }

  const applyOptimizations = async () => {
    const targetImage = processedImage || selectedImage
    if (!targetImage) {
      alert('请先完成前面的步骤！')
      return
    }
    
    setIsLoading(true)
    try {
      const response = await makeAuthenticatedRequest(`${API_BASE}/optimize_image`, {
        method: 'POST',
        body: JSON.stringify({ 
          image_path: targetImage,
          brightness: brightness[0],
          contrast: contrast[0],
          overlay_text: overlayText
        })
      })
      
      const data = await response.json()
      if (response.ok) {
        setOptimizedImage(data.image)
        alert('图片优化已完成！')
      } else {
        alert('图片优化失败: ' + data.error)
      }
    } catch (error) {
      console.error('Optimize image error:', error)
      alert('图片优化过程中发生错误')
    } finally {
      setIsLoading(false)
    }
  }

  const refreshUserProfile = async () => {
    const token = localStorage.getItem('access_token')
    if (token) {
      await fetchUserProfile(token)
    }
  }

  const downloadImage = () => {
    const imageToDownload = optimizedImage || processedImage || selectedImage
    if (imageToDownload) {
      const link = document.createElement('a')
      link.href = imageToDownload
      link.download = 'ozon_product_image.png'
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
    } else {
      alert('没有可下载的图片！')
    }
  }

  const getCurrentPreviewImage = () => {
    if (optimizedImage) return optimizedImage
    if (processedImage) return processedImage
    if (selectedImage) return selectedImage
    return uploadedImage
  }

  const logout = () => {
    localStorage.removeItem('access_token')
    setIsAuthenticated(false)
    setUser(null)
    // 重置应用状态
    setCurrentStep(1)
    setUploadedImage(null)
    setUploadedFilename('')
    setAiPrompts([])
    setSelectedPrompt('')
    setGeneratedImages([])
    setSelectedImage('')
    setProcessedImage('')
    setOptimizedImage('')
  }

  const getQuotaProgress = (used, total) => {
    if (total === -1) return 0 // 无限制
    return (used / total) * 100
  }

  const getQuotaColor = (used, total) => {
    if (total === -1) return 'text-green-600'
    const percentage = (used / total) * 100
    if (percentage >= 90) return 'text-red-600'
    if (percentage >= 70) return 'text-yellow-600'
    return 'text-green-600'
  }

  if (authLoading) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center">
        <div className="flex items-center gap-3">
          <Loader2 className="w-6 h-6 animate-spin" />
          <span>加载中...</span>
        </div>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <AuthComponent onAuthSuccess={() => {
      setIsAuthenticated(true)
      fetchUserProfile(localStorage.getItem('access_token'))
    }} />
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 p-4">
      <div className="max-w-6xl mx-auto">
        {/* 顶部导航 */}
        <div className="flex justify-between items-center mb-8">
          <div>
            <h1 className="text-4xl font-bold text-gray-900 mb-2">Ozon AI 首图制作工具</h1>
            <p className="text-lg text-gray-600">一站式AI商品首图制作解决方案</p>
          </div>
          
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2 text-sm text-gray-600">
              <User className="w-4 h-4" />
              <span>{user?.email}</span>
              {user?.subscription_type !== 'free' && (
                <Crown className="w-4 h-4 text-yellow-500" />
              )}
            </div>
            <Button variant="outline" onClick={logout}>
              <LogOut className="w-4 h-4 mr-2" />
              退出
            </Button>
          </div>
        </div>

        {/* 配额显示 */}
        <Card className="mb-8">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Crown className="w-5 h-5" />
              今日配额使用情况
              <span className="text-sm font-normal text-gray-500">
                ({user?.subscription_type === 'free' ? '免费版' : 
                  user?.subscription_type === 'basic' ? '基础版' : 
                  user?.subscription_type === 'pro' ? '专业版' : '企业版'})
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div className="space-y-2">
                <div className="flex justify-between text-sm">
                  <span>图片上传</span>
                  <span className={getQuotaColor(user?.today_usage?.image_upload || 0, user?.quota?.image_upload || 0)}>
                    {user?.today_usage?.image_upload || 0}/{user?.quota?.image_upload === -1 ? '∞' : user?.quota?.image_upload || 0}
                  </span>
                </div>
                <Progress value={getQuotaProgress(user?.today_usage?.image_upload || 0, user?.quota?.image_upload || 0)} className="h-2" />
              </div>
              
              <div className="space-y-2">
                <div className="flex justify-between text-sm">
                  <span>AI提示词</span>
                  <span className={getQuotaColor(user?.today_usage?.prompt_generation || 0, user?.quota?.prompt_generation || 0)}>
                    {user?.today_usage?.prompt_generation || 0}/{user?.quota?.prompt_generation === -1 ? '∞' : user?.quota?.prompt_generation || 0}
                  </span>
                </div>
                <Progress value={getQuotaProgress(user?.today_usage?.prompt_generation || 0, user?.quota?.prompt_generation || 0)} className="h-2" />
              </div>
              
              <div className="space-y-2">
                <div className="flex justify-between text-sm">
                  <span>AI图片生成</span>
                  <span className={getQuotaColor(user?.today_usage?.image_generation || 0, user?.quota?.image_generation || 0)}>
                    {user?.today_usage?.image_generation || 0}/{user?.quota?.image_generation === -1 ? '∞' : user?.quota?.image_generation || 0}
                  </span>
                </div>
                <Progress value={getQuotaProgress(user?.today_usage?.image_generation || 0, user?.quota?.image_generation || 0)} className="h-2" />
              </div>
              
              <div className="space-y-2">
                <div className="flex justify-between text-sm">
                  <span>去水印</span>
                  <span className={getQuotaColor(user?.today_usage?.watermark_removal || 0, user?.quota?.watermark_removal || 0)}>
                    {user?.today_usage?.watermark_removal || 0}/{user?.quota?.watermark_removal === -1 ? '∞' : user?.quota?.watermark_removal || 0}
                  </span>
                </div>
                <Progress value={getQuotaProgress(user?.today_usage?.watermark_removal || 0, user?.quota?.watermark_removal || 0)} className="h-2" />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* 步骤指示器 */}
        <div className="flex justify-center mb-8">
          <div className="flex items-center space-x-4">
            {[1, 2, 3, 4, 5].map((step) => (
              <div key={step} className="flex items-center">
                <div className={`w-10 h-10 rounded-full flex items-center justify-center text-white font-semibold ${
                  currentStep >= step ? 'bg-blue-600' : 'bg-gray-300'
                }`}>
                  {step}
                </div>
                {step < 5 && <div className={`w-16 h-1 ${currentStep > step ? 'bg-blue-600' : 'bg-gray-300'}`} />}
              </div>
            ))}
          </div>
        </div>

        {/* 加载指示器 */}
        {isLoading && (
          <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
            <div className="bg-white p-6 rounded-lg flex items-center gap-3">
              <Loader2 className="w-6 h-6 animate-spin" />
              <span>处理中，请稍候...</span>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* 左侧：操作面板 */}
          <div className="space-y-6">
            {/* 步骤1：上传图片 */}
            <Card className={currentStep === 1 ? 'ring-2 ring-blue-500' : ''}>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Upload className="w-5 h-5" />
                  步骤1：上传商品图片
                </CardTitle>
                <CardDescription>
                  上传您的商品图片，建议使用白底图以获得更好的AI生成效果
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center">
                  <Input
                    type="file"
                    accept="image/*"
                    onChange={handleImageUpload}
                    className="hidden"
                    id="image-upload"
                    disabled={isLoading}
                  />
                  <Label htmlFor="image-upload" className="cursor-pointer">
                    <div className="flex flex-col items-center gap-2">
                      <Upload className="w-8 h-8 text-gray-400" />
                      <span className="text-sm text-gray-600">点击选择图片文件</span>
                    </div>
                  </Label>
                </div>
              </CardContent>
            </Card>

            {/* 步骤2：生成AI提示词 */}
            <Card className={currentStep === 2 ? 'ring-2 ring-blue-500' : ''}>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Wand2 className="w-5 h-5" />
                  步骤2：生成AI场景提示词
                </CardTitle>
                <CardDescription>
                  AI将根据您的商品生成贴合俄罗斯消费者审美的场景提示词
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Button 
                  onClick={generateAIPrompts} 
                  disabled={!uploadedImage || isLoading}
                  className="w-full"
                >
                  {isLoading ? '生成中...' : '生成提示词'}
                </Button>
                
                {aiPrompts.length > 0 && (
                  <div className="mt-4">
                    <Label className="text-sm font-medium">选择一个提示词：</Label>
                    <RadioGroup value={selectedPrompt} onValueChange={setSelectedPrompt} className="mt-2">
                      {aiPrompts.map((prompt, index) => (
                        <div key={index} className="flex items-start space-x-2">
                          <RadioGroupItem value={prompt} id={`prompt-${index}`} className="mt-1" />
                          <Label htmlFor={`prompt-${index}`} className="text-sm leading-relaxed">
                            {prompt}
                          </Label>
                        </div>
                      ))}
                    </RadioGroup>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* 步骤3：生成AI头图 */}
            <Card className={currentStep === 3 ? 'ring-2 ring-blue-500' : ''}>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Image className="w-5 h-5" />
                  步骤3：生成AI头图
                </CardTitle>
                <CardDescription>
                  基于选择的提示词生成多张3:4比例的商品头图
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Button 
                  onClick={generateAIImages} 
                  disabled={!selectedPrompt || isLoading}
                  className="w-full"
                >
                  {isLoading ? '生成中...' : '生成头图'}
                </Button>
                
                {generatedImages.length > 0 && (
                  <div className="mt-4">
                    <Label className="text-sm font-medium">选择一张图片：</Label>
                    <RadioGroup value={selectedImage} onValueChange={setSelectedImage} className="mt-2">
                      <div className="grid grid-cols-2 gap-2">
                        {generatedImages.map((image, index) => (
                          <div key={index} className="relative">
                            <RadioGroupItem 
                              value={image} 
                              id={`image-${index}`} 
                              className="absolute top-2 left-2 z-10"
                            />
                            <Label htmlFor={`image-${index}`} className="cursor-pointer">
                              <img 
                                src={image}
                                alt={`Generated ${index}`}
                                className="w-full h-32 object-cover rounded border-2 border-transparent hover:border-blue-500"
                              />
                            </Label>
                          </div>
                        ))}
                      </div>
                    </RadioGroup>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* 步骤4：去水印 */}
            <Card className={currentStep === 4 ? 'ring-2 ring-blue-500' : ''}>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Eraser className="w-5 h-5" />
                  步骤4：去水印
                </CardTitle>
                <CardDescription>
                  移除生成图片中的水印
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Button 
                  onClick={removeWatermark} 
                  disabled={!selectedImage || isLoading}
                  className="w-full"
                >
                  {isLoading ? '处理中...' : '去水印'}
                </Button>
              </CardContent>
            </Card>

            {/* 步骤5：图片优化 */}
            <Card className={currentStep === 5 ? 'ring-2 ring-blue-500' : ''}>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Settings className="w-5 h-5" />
                  步骤5：基础图片优化
                </CardTitle>
                <CardDescription>
                  调整亮度、对比度或添加文字
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div>
                  <Label className="text-sm font-medium">亮度: {brightness[0]}%</Label>
                  <Slider
                    value={brightness}
                    onValueChange={setBrightness}
                    max={200}
                    min={50}
                    step={1}
                    className="mt-2"
                  />
                </div>
                
                <div>
                  <Label className="text-sm font-medium">对比度: {contrast[0]}%</Label>
                  <Slider
                    value={contrast}
                    onValueChange={setContrast}
                    max={200}
                    min={50}
                    step={1}
                    className="mt-2"
                  />
                </div>
                
                <div>
                  <Label htmlFor="overlay-text" className="text-sm font-medium">添加文字</Label>
                  <Textarea
                    id="overlay-text"
                    placeholder="输入要添加的文字（如产品卖点）"
                    value={overlayText}
                    onChange={(e) => setOverlayText(e.target.value)}
                    className="mt-2"
                  />
                </div>
                
                <div className="flex gap-2">
                  <Button onClick={applyOptimizations} className="flex-1" disabled={isLoading}>
                    应用优化
                  </Button>
                  <Button onClick={downloadImage} variant="outline" className="flex items-center gap-2">
                    <Download className="w-4 h-4" />
                    下载
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* 右侧：预览区域 */}
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle>图片预览</CardTitle>
                <CardDescription>
                  当前处理步骤的图片预览
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="aspect-[3/4] bg-gray-100 rounded-lg flex items-center justify-center border-2 border-dashed border-gray-300">
                  {getCurrentPreviewImage() ? (
                    <img 
                      src={getCurrentPreviewImage()}
                      alt="Preview" 
                      className="max-w-full max-h-full object-contain rounded"
                      style={{
                        filter: `brightness(${brightness[0]}%) contrast(${contrast[0]}%)`
                      }}
                    />
                  ) : (
                    <div className="text-center text-gray-500">
                      <Image className="w-16 h-16 mx-auto mb-2 opacity-50" />
                      <p>上传图片后将在此显示预览</p>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* 处理历史 */}
            <Card>
              <CardHeader>
                <CardTitle>处理历史</CardTitle>
                <CardDescription>
                  查看各个步骤的处理结果
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-2 text-sm">
                  <div className={`p-2 rounded ${uploadedImage ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-500'}`}>
                    ✓ 图片上传 {uploadedImage ? '完成' : '待完成'}
                  </div>
                  <div className={`p-2 rounded ${aiPrompts.length > 0 ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-500'}`}>
                    ✓ AI提示词生成 {aiPrompts.length > 0 ? '完成' : '待完成'}
                  </div>
                  <div className={`p-2 rounded ${generatedImages.length > 0 ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-500'}`}>
                    ✓ AI头图生成 {generatedImages.length > 0 ? '完成' : '待完成'}
                  </div>
                  <div className={`p-2 rounded ${processedImage ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-500'}`}>
                    ✓ 去水印处理 {processedImage ? '完成' : '待完成'}
                  </div>
                  <div className={`p-2 rounded ${currentStep >= 5 ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-500'}`}>
                    ✓ 图片优化 {currentStep >= 5 ? '可用' : '待完成'}
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  )
}

// 认证组件
function AuthComponent({ onAuthSuccess }) {
  const [isLogin, setIsLogin] = useState(true)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [message, setMessage] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setIsLoading(true)
    setMessage('')

    try {
      if (!isLogin && password !== confirmPassword) {
        setMessage('密码确认不匹配')
        return
      }

      const endpoint = isLogin ? '/api/auth/login' : '/api/auth/register'
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ email, password })
      })

      const data = await response.json()

      if (response.ok) {
        if (isLogin) {
          localStorage.setItem('access_token', data.access_token)
          onAuthSuccess()
        } else {
          setMessage(data.message)
          setIsLogin(true) // 注册成功后切换到登录
        }
      } else {
        setMessage(data.error)
      }
    } catch (error) {
      setMessage('网络错误，请稍后重试')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="text-center">
          <CardTitle className="text-2xl">Ozon AI 首图制作工具</CardTitle>
          <CardDescription>
            {isLogin ? '登录您的账户' : '创建新账户'}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Tabs value={isLogin ? 'login' : 'register'} onValueChange={(value) => setIsLogin(value === 'login')}>
            <TabsList className="grid w-full grid-cols-2">
              <TabsTrigger value="login">登录</TabsTrigger>
              <TabsTrigger value="register">注册</TabsTrigger>
            </TabsList>
            
            <TabsContent value="login" className="space-y-4">
              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <Label htmlFor="email">邮箱</Label>
                  <Input
                    id="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="password">密码</Label>
                  <Input
                    id="password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                </div>
                <Button type="submit" className="w-full" disabled={isLoading}>
                  {isLoading ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : null}
                  登录
                </Button>
              </form>
            </TabsContent>
            
            <TabsContent value="register" className="space-y-4">
              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <Label htmlFor="email">邮箱</Label>
                  <Input
                    id="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="password">密码</Label>
                  <Input
                    id="password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    minLength={6}
                  />
                </div>
                <div>
                  <Label htmlFor="confirmPassword">确认密码</Label>
                  <Input
                    id="confirmPassword"
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                    minLength={6}
                  />
                </div>
                <Button type="submit" className="w-full" disabled={isLoading}>
                  {isLoading ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : null}
                  注册
                </Button>
              </form>
            </TabsContent>
          </Tabs>
          
          {message && (
            <div className={`mt-4 p-3 rounded text-sm ${
              message.includes('成功') ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
            }`}>
              {message}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

export default App
